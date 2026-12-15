from __future__ import annotations

import base64
import logging
from typing import Any, Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class SarvamVoiceService:
    """
    Optional Indic Voice Hook (Sarvam AI):
      - When SARVAM_API_KEY is present in .env:
        - STT: Saaras V4 (`saaras:v4`)
        - TTS: Bulbul V4 Flash (`bulbul:v4-flash`)
      - When unset: returns None cleanly so callers fall back to zero-config
        Groq `whisper-large-v3-turbo` + `edge-tts` (`te-IN-ShrutiNeural`, `hi-IN-SwaraNeural`, `en-IN-NeerjaNeural`).
    """

    @property
    def is_configured(self) -> bool:
        return bool((settings.sarvam_api_key or "").strip())

    async def transcribe_saaras(
        self, audio_bytes: bytes, filename: str = "voice.webm", language: str = "unknown"
    ) -> Optional[dict[str, Any]]:
        if not self.is_configured or not audio_bytes:
            return None
        try:
            async with httpx.AsyncClient(timeout=18.0) as client:
                resp = await client.post(
                    "https://api.sarvam.ai/speech-to-text",
                    headers={"api-subscription-key": settings.sarvam_api_key.strip()},
                    files={"file": (filename, audio_bytes, "audio/webm")},
                    data={"model": "saaras:v4", "language_code": language if language != "auto" else "unknown"},
                )
                resp.raise_for_status()
                data = resp.json()
                tx = str(data.get("transcript") or "").strip()
                if tx:
                    return {"transcript": tx, "language": data.get("language_code", language), "model": "sarvam:saaras-v4"}
        except Exception as exc:
            logger.warning("Sarvam Saaras V4 STT fallback (%s): %s", type(exc).__name__, exc)
        return None

    async def synthesize_bulbul(self, text: str, language: str = "te-IN") -> Optional[bytes]:
        if not self.is_configured or not (text or "").strip():
            return None
        lang_code = language if language in ("te-IN", "hi-IN", "en-IN") else "en-IN"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.sarvam.ai/text-to-speech",
                    headers={
                        "api-subscription-key": settings.sarvam_api_key.strip(),
                        "Content-Type": "application/json",
                    },
                    json={
                        "inputs": [text[:500]],
                        "target_language_code": lang_code,
                        "model": "bulbul:v4-flash",
                        "speaker": "anushka",
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                audios = data.get("audios") or []
                if audios:
                    return base64.b64decode(audios[0])
        except Exception as exc:
            logger.warning("Sarvam Bulbul V4 Flash TTS fallback (%s): %s", type(exc).__name__, exc)
        return None


sarvam_service = SarvamVoiceService()
