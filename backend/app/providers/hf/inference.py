from __future__ import annotations

import asyncio
from typing import Any, Optional

from app.config import settings


class HuggingFacePretrainedClient:
    """
    Pretrained Hugging Face Models via `huggingface_hub.InferenceClient` (gated by optional `HF_TOKEN`):
      1. Audio Deepfake / Spoof Classification (`audio_classification`) for KavachScam
      2. Zero-Shot Classification (`facebook/bart-large-mnli`) for unseen scam transcripts & caregiver check-ins
    Gracefully falls back to deterministic local scoring when `HF_TOKEN` is unset or API times out.
    """

    def _client(self):
        from huggingface_hub import InferenceClient

        return InferenceClient(token=settings.hf_token, timeout=settings.external_api_timeout_sec)

    async def classify_audio_deepfake(self, audio_bytes: bytes) -> Optional[dict[str, Any]]:
        if not settings.hf_token or not audio_bytes:
            return None

        def _call() -> dict[str, Any]:
            client = self._client()
            preds = client.audio_classification(
                audio=audio_bytes,
                model=settings.hf_audio_deepfake_model,
            )
            fake_prob = 0.0
            raw_labels = []
            for p in preds:
                lbl = str(getattr(p, "label", "") or p.get("label", "")).lower()
                sc = float(getattr(p, "score", 0.0) or p.get("score", 0.0))
                raw_labels.append({"label": lbl, "score": round(sc, 4)})
                if any(k in lbl for k in ("fake", "spoof", "synthetic", "ai", "deepfake")):
                    fake_prob = max(fake_prob, sc * 100.0)
            return {
                "synthetic_voice_probability": round(fake_prob, 1),
                "labels": raw_labels,
                "model": settings.hf_audio_deepfake_model,
                "source": f"HF Inference ({settings.hf_audio_deepfake_model})",
            }

        try:
            return await asyncio.to_thread(_call)
        except Exception:
            return None

    async def zero_shot_classify(
        self,
        text: str,
        candidate_labels: list[str],
    ) -> Optional[dict[str, Any]]:
        if not settings.hf_token or not text.strip():
            return None

        def _call() -> dict[str, Any]:
            client = self._client()
            res = client.zero_shot_classification(
                text=text[:1500],
                candidate_labels=candidate_labels,
                model=settings.hf_zero_shot_model,
            )
            # huggingface_hub >= 0.25 returns list[ZeroShotClassificationOutputElement]
            scores: dict[str, float] = {}
            if isinstance(res, list):
                for item in res:
                    lbl = str(getattr(item, "label", "") or item.get("label", ""))
                    sc = float(getattr(item, "score", 0.0) or item.get("score", 0.0))
                    scores[lbl] = round(sc, 4)
            elif isinstance(res, dict):
                for lbl, sc in zip(res.get("labels", []), res.get("scores", [])):
                    scores[str(lbl)] = round(float(sc), 4)
            return {
                "scores": scores,
                "model": settings.hf_zero_shot_model,
                "source": f"HF Zero-Shot ({settings.hf_zero_shot_model})",
            }

        try:
            return await asyncio.to_thread(_call)
        except Exception:
            return None


hf_client = HuggingFacePretrainedClient()
