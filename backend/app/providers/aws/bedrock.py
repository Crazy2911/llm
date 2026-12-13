from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import time
from typing import Any, Literal, Optional

from app.config import STATE_DIR, settings
from app.events import event_bus
from app.providers.aws.session import get_boto_session, track_aws_cost
from app.providers.base import ImageGenProvider, LLMProvider
from app.schemas import Severity


ModelTier = Literal["fast", "deep"]

# Per-1K-token rough USD estimates for telemetry & $200 budget visibility
TIER_COST_PER_1K: dict[str, float] = {
    "amazon.nova-micro-v1:0": 0.00004,
    "amazon.nova-lite-v1:0": 0.00008,
    "apac.amazon.nova-pro-v1:0": 0.0008,
    "us.amazon.nova-pro-v1:0": 0.0008,
    "anthropic.claude-sonnet-4-6": 0.003,
}


def select_bedrock_model(tier: ModelTier = "deep") -> tuple[str, str]:
    """
    2-Tier Bedrock Model Router (Region-Aware & Non-Retired):
      - fast: amazon.nova-lite-v1:0 (fallback amazon.nova-micro-v1:0)
      - deep: region-matched Nova Pro (us. / eu. / apac.amazon.nova-pro-v1:0), fallback anthropic.claude-sonnet-4-6
    """
    if tier == "fast":
        return settings.bedrock_fast_model_id, settings.bedrock_micro_model_id
    return settings.effective_nova_pro_model_id, settings.bedrock_secondary_model_id


class AwsBedrockLLMProvider(LLMProvider):
    """
    Amazon Bedrock Converse API with:
      - 2-Tier Model Router (fast: Nova Lite/Micro, deep: Nova Pro / Claude Sonnet 4.6)
      - Optional Bedrock Guardrails (`BEDROCK_GUARDRAIL_ID` + `BEDROCK_GUARDRAIL_VERSION`)
      - Automatic primary -> secondary model fallback & token cost telemetry
    """

    tool_label = "AWS Bedrock Converse"

    def _client(self):
        return get_boto_session(settings.aws_bedrock_region).client("bedrock-runtime")

    async def generate_text(
        self,
        prompt: str,
        system: str = "",
        context: Optional[dict[str, Any]] = None,
    ) -> str:
        ctx = context or {}
        tier: ModelTier = ctx.get("tier", "deep")
        primary_model, secondary_model = select_bedrock_model(tier)
        t0 = time.perf_counter()

        def _invoke(model_id: str) -> tuple[str, int, float]:
            client = self._client()
            kwargs: dict[str, Any] = {
                "modelId": model_id,
                "messages": [{"role": "user", "content": [{"text": prompt}]}],
                "inferenceConfig": {
                    "maxTokens": settings.bedrock_max_tokens,
                    "temperature": 0.25 if tier == "fast" else 0.35,
                },
            }
            if system:
                kwargs["system"] = [{"text": system}]
            if settings.bedrock_guardrail_id:
                kwargs["guardrailConfig"] = {
                    "guardrailIdentifier": settings.bedrock_guardrail_id,
                    "guardrailVersion": settings.bedrock_guardrail_version,
                    "trace": "enabled",
                }
            resp = client.converse(**kwargs)
            usage = resp.get("usage", {})
            tokens = int(usage.get("totalTokens", max(80, len(prompt) // 4 + 120)))
            est_usd = round((tokens / 1000.0) * TIER_COST_PER_1K.get(model_id, 0.001), 6)
            track_aws_cost(est_usd)
            blocks = resp.get("output", {}).get("message", {}).get("content", [])
            text = "".join(b.get("text", "") for b in blocks if "text" in b)
            return text, tokens, est_usd

        def _call_with_secondary() -> tuple[str, str, int, float]:
            reg = (settings.aws_bedrock_region or settings.aws_region or "").lower()
            prefix = "apac." if reg.startswith("ap-") else ("eu." if reg.startswith("eu-") else ("us." if reg.startswith("us-") else ""))
            candidates: list[str] = []
            # In ap-southeast-2, route fast tier straight to verified apac.amazon.nova-micro-v1:0 on attempt #1
            if tier == "fast" and reg == "ap-southeast-2":
                candidates.append(settings.effective_nova_micro_model_id)
            candidates.append(primary_model)
            if prefix and not primary_model.startswith(("us.", "eu.", "apac.", "au.", "global.")):
                candidates.append(f"{prefix}{primary_model}")
            candidates.append(secondary_model)
            if prefix and not secondary_model.startswith(("us.", "eu.", "apac.", "au.", "global.")):
                candidates.append(f"{prefix}{secondary_model}")

            seen: set[str] = set()
            deduped = [c for c in candidates if not (c in seen or seen.add(c))]

            last_err: Optional[Exception] = None
            for cand in deduped:
                try:
                    text, tokens, cost = _invoke(cand)
                    return text, cand, tokens, cost
                except Exception as exc:
                    last_err = exc
            raise last_err if last_err else RuntimeError("Bedrock Converse invocation failed")

        text, used_model, tokens, est_usd = await asyncio.to_thread(_call_with_secondary)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        await event_bus.publish(
            agent_name=ctx.get("agent_name", "ModelRouter"),
            tool_used=f"Bedrock Router [{tier.upper()}: {used_model}]",
            detail=f"Completed {tier}-tier inference ({tokens} tokens, est. ${est_usd:.5f}).",
            severity=Severity.INFO,
            domino_id=ctx.get("domino_id"),
            latency_ms=elapsed_ms,
            model_tier=f"{tier}:{used_model}",
            metadata={"tokens": tokens, "cost_usd": est_usd, "model_id": used_model},
        )
        return text

    async def analyze_image(
        self,
        image_bytes: bytes,
        prompt: str,
        context: Optional[dict[str, Any]] = None,
    ) -> str:
        ctx = context or {}
        primary_model, secondary_model = select_bedrock_model("deep")

        def _call() -> str:
            client = self._client()
            fmt = "png" if image_bytes[:8].startswith(b"\x89PNG") else "jpeg"
            for mid in (primary_model, secondary_model):
                try:
                    kwargs: dict[str, Any] = {
                        "modelId": mid,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"image": {"format": fmt, "source": {"bytes": image_bytes}}},
                                    {"text": prompt},
                                ],
                            }
                        ],
                        "inferenceConfig": {"maxTokens": settings.bedrock_max_tokens, "temperature": 0.2},
                    }
                    if settings.bedrock_guardrail_id:
                        kwargs["guardrailConfig"] = {
                            "guardrailIdentifier": settings.bedrock_guardrail_id,
                            "guardrailVersion": settings.bedrock_guardrail_version,
                        }
                    resp = client.converse(**kwargs)
                    track_aws_cost(0.0035)
                    blocks = resp.get("output", {}).get("message", {}).get("content", [])
                    return "".join(b.get("text", "") for b in blocks if "text" in b)
                except Exception:
                    if mid == secondary_model:
                        raise
            return ""

        return await asyncio.to_thread(_call)


class AwsStabilityImageProvider(ImageGenProvider):
    """
    Primary Amazon Bedrock Storybook Illustration Generator:
      1. Amazon Titan Image Generator v2 (`amazon.titan-image-generator-v2:0`) at 1024x576
      2. Secondary Bedrock fallback: Stability AI (`stability.stable-image-core-v1:1`)
      Logs exact exceptions whenever any image provider fails so errors are never hidden.
    """

    tool_label = "AWS Bedrock Titan Image Generator v2"

    def __init__(self) -> None:
        self._cache_dir = STATE_DIR / "storybook_image_cache"
        self._cache_dir.mkdir(parents=True, exist_ok=True)

    async def generate_panel(
        self,
        title: str,
        caption: str,
        scene_prompt: str,
        panel_index: int,
    ) -> tuple[bytes, str]:
        import logging

        logger = logging.getLogger("kutumbos.imagegen")
        cache_key = hashlib.sha256(f"titanv2|{title}|{caption}|{scene_prompt[:180]}|{panel_index}".encode()).hexdigest()[:16]
        cached_path = self._cache_dir / f"{cache_key}.png"
        if cached_path.exists() and cached_path.stat().st_size > 2048:
            return cached_path.read_bytes(), "png"

        def _call() -> bytes:
            client = get_boto_session(settings.aws_bedrock_region).client("bedrock-runtime")
            clean_prompt = (
                f"Crisp hand-painted children's picture book illustration, rich colors, sharp details: "
                f"{scene_prompt[:420]}"
            )
            last_exc: Exception | None = None

            # 1. Primary: Amazon Titan Image Generator v2 (`amazon.titan-image-generator-v2:0`)
            try:
                titan_body = json.dumps(
                    {
                        "taskType": "TEXT_IMAGE",
                        "textToImageParams": {
                            "text": clean_prompt[:512],
                            "negativeText": "blurry, starfield, dark noise, text, watermark, scary",
                        },
                        "imageGenerationConfig": {
                            "numberOfImages": 1,
                            "quality": "standard",
                            "height": 576,
                            "width": 1024,
                            "cfgScale": 8.0,
                            "seed": 42 + panel_index,
                        },
                    }
                )
                resp = client.invoke_model(
                    modelId="amazon.titan-image-generator-v2:0",
                    body=titan_body,
                    contentType="application/json",
                    accept="application/json",
                )
                payload = json.loads(resp["body"].read())
                imgs = payload.get("images") or []
                if imgs:
                    raw = base64.b64decode(imgs[0])
                    cached_path.write_bytes(raw)
                    track_aws_cost(0.008)
                    return raw
            except Exception as exc:
                logger.warning("Bedrock amazon.titan-image-generator-v2:0 failed for '%s': %s", title, exc)
                last_exc = exc

            # 2. Secondary Bedrock fallback: Stability AI
            body = json.dumps(
                {
                    "prompt": clean_prompt[:500],
                    "negative_prompt": "blurry, starfield, scary, dark horror, text watermark",
                    "aspect_ratio": "16:9",
                    "output_format": "png",
                    "seed": 42 + panel_index,
                }
            )
            for mid in (settings.bedrock_image_model_id, settings.bedrock_image_secondary_model_id):
                try:
                    resp = client.invoke_model(
                        modelId=mid,
                        body=body,
                        contentType="application/json",
                        accept="application/json",
                    )
                    payload = json.loads(resp["body"].read())
                    img_b64 = payload["images"][0]
                    raw = base64.b64decode(img_b64)
                    cached_path.write_bytes(raw)
                    track_aws_cost(0.03)
                    return raw
                except Exception as exc:
                    logger.warning("Bedrock %s failed for '%s': %s", mid, title, exc)
                    last_exc = exc
            raise last_exc or RuntimeError("All Bedrock image generation providers failed")

        png_bytes = await asyncio.to_thread(_call)
        return png_bytes, "png"
