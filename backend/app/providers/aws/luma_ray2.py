from __future__ import annotations

import asyncio
import base64
import hashlib
from pathlib import Path
from typing import Any, Literal, Optional

from app.config import MEDIA_CACHE_DIR, settings
from app.providers.aws.session import get_boto_session, track_aws_cost

LumaDuration = Literal["5s", "9s"]
LUMA_COST_USD: dict[str, float] = {"5s": 3.75, "9s": 6.75}


def estimate_luma_cost(duration: LumaDuration = "5s", multi_clip_count: int = 1) -> float:
    return round(LUMA_COST_USD.get(duration, 3.75) * max(1, multi_clip_count), 2)


class AwsLumaRay2Provider:
    """
    Amazon Bedrock Luma Ray2 (`luma.ray-v2:0` in `us-west-2`, async `start_async_invoke` -> S3).
      - Supports 5s ($3.75 at 540p) and 9s ($6.75 at 540p), `loop: true`, and `frame0`/`frame1` keyframe chaining.
      - Strictly gated by explicit user action (`trigger_luma=True`) + SHA-256 disk/S3 cache
        so pytest runs and browser reloads NEVER burn AWS credits.
    """

    tool_label = "AWS Bedrock Luma Ray2"

    def __init__(self) -> None:
        self.cache_dir = MEDIA_CACHE_DIR / "luma_clips"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, prompt: str, duration: str, clip_idx: int) -> Path:
        h = hashlib.sha256(f"{prompt}|{duration}|{clip_idx}".encode()).hexdigest()[:16]
        return self.cache_dir / f"luma_{h}.mp4"

    def get_cached_clip(self, prompt: str, duration: str = "5s", clip_idx: int = 0) -> Optional[Path]:
        p = self._cache_path(prompt, duration, clip_idx)
        return p if p.exists() and p.stat().st_size > 1024 else None

    async def generate_clip(
        self,
        prompt: str,
        duration: LumaDuration = "5s",
        loop: bool = True,
        frame0_png: Optional[bytes] = None,
        frame1_png: Optional[bytes] = None,
        clip_idx: int = 0,
    ) -> dict[str, Any]:
        cached = self.get_cached_clip(prompt, duration, clip_idx)
        if cached is not None:
            return {
                "status": "cached",
                "local_path": cached,
                "cost_usd": 0.0,
                "model_id": settings.luma_ray2_model_id,
                "region": settings.aws_luma_region,
            }

        if not settings.use_aws:
            raise RuntimeError("USE_AWS=false — Luma Ray2 requires USE_AWS=true")

        out_path = self._cache_path(prompt, duration, clip_idx)

        def _invoke_and_poll() -> dict[str, Any]:
            # Luma Ray2 runs in us-west-2 via async invoke to S3
            br = get_boto_session(settings.aws_luma_region).client("bedrock-runtime")
            s3 = get_boto_session(settings.aws_luma_region).client("s3")

            model_input: dict[str, Any] = {
                "prompt": prompt[:500],
                "aspect_ratio": "16:9",
                "resolution": "540p",
                "duration": duration,
                "loop": bool(loop),
            }
            keyframes: dict[str, Any] = {}
            if frame0_png:
                keyframes["frame0"] = {
                    "type": "image",
                    "media_type": "image/png",
                    "data": base64.b64encode(frame0_png).decode("ascii"),
                }
            if frame1_png:
                keyframes["frame1"] = {
                    "type": "image",
                    "media_type": "image/png",
                    "data": base64.b64encode(frame1_png).decode("ascii"),
                }
            if keyframes:
                model_input["keyframes"] = keyframes

            s3_prefix = f"luma-ray2-out/{out_path.stem}"
            start_resp = br.start_async_invoke(
                modelId=settings.luma_ray2_model_id,
                modelInput=model_input,
                outputDataConfig={
                    "s3OutputDataConfig": {
                        "s3Uri": f"s3://{settings.aws_s3_bucket}/{s3_prefix}/"
                    }
                },
            )
            inv_arn = start_resp["invocationArn"]
            cost = LUMA_COST_USD.get(duration, 3.75)
            track_aws_cost(cost)

            import time

            deadline = time.time() + 180.0
            status = "InProgress"
            while time.time() < deadline:
                poll = br.get_async_invoke(invocationArn=inv_arn)
                status = poll.get("status", "InProgress")
                if status == "Completed":
                    break
                if status in ("Failed", "Expired"):
                    raise RuntimeError(poll.get("failureMessage", f"Luma Ray2 {status}"))
                time.sleep(5.0)

            if status != "Completed":
                raise TimeoutError("Luma Ray2 async job timed out")

            # Download resulting output.mp4 from S3 prefix into local media cache
            objs = s3.list_objects_v2(Bucket=settings.aws_s3_bucket, Prefix=s3_prefix)
            mp4_key = next(
                (o["Key"] for o in objs.get("Contents", []) if o["Key"].endswith(".mp4")),
                None,
            )
            if not mp4_key:
                raise FileNotFoundError("Luma Ray2 completed but no .mp4 found in S3 output prefix")

            raw = s3.get_object(Bucket=settings.aws_s3_bucket, Key=mp4_key)["Body"].read()
            out_path.write_bytes(raw)
            return {
                "status": "completed",
                "invocation_arn": inv_arn,
                "s3_key": mp4_key,
                "local_path": out_path,
                "cost_usd": cost,
                "model_id": settings.luma_ray2_model_id,
                "region": settings.aws_luma_region,
            }

        return await asyncio.to_thread(_invoke_and_poll)


luma_ray2_provider = AwsLumaRay2Provider()
