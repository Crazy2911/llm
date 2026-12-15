from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any, Optional

from app.config import settings

logger = logging.getLogger(__name__)


class GroqService:
    """
    Free-tier ultra-fast Groq provider:
      - Audio STT (Telugu, Hindi, English auto-detect): `whisper-large-v3-turbo`
      - Fast LLM fallback (scam classification, RAG, JSON extraction): `llama-3.3-70b-versatile`
    """

    def __init__(self) -> None:
        self._client = None

    @property
    def is_configured(self) -> bool:
        return bool((settings.groq_api_key or "").strip())

    def _get_client(self):
        if not self.is_configured:
            return None
        if self._client is None:
            from groq import Groq

            self._client = Groq(api_key=settings.groq_api_key.strip())
        return self._client

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        filename: str = "recording.webm",
        language: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        """
        Transcribe live or uploaded audio via Groq `whisper-large-v3-turbo`.
        Leave language=None (or 'auto') to auto-detect Telugu, Hindi, and English.
        Returns {transcript, language, duration_sec, words[]}.
        """
        client = self._get_client()
        if client is None or not audio_bytes:
            return None

        lang_code: Optional[str] = None
        if language and language.lower() not in ("auto", ""):
            lang_code = language.split("-")[0].lower()

        def _call() -> dict[str, Any]:
            kwargs: dict[str, Any] = {
                "file": (filename or "audio.webm", audio_bytes),
                "model": settings.groq_whisper_model,
                "response_format": "verbose_json",
                "timestamp_granularities": ["word", "segment"],
            }
            if lang_code:
                kwargs["language"] = lang_code

            resp = client.audio.transcriptions.create(**kwargs)
            text = (getattr(resp, "text", None) or "").strip()
            detected_lang = getattr(resp, "language", None) or lang_code or "en"
            duration = float(getattr(resp, "duration", 0.0) or 0.0)
            raw_words = getattr(resp, "words", None) or []
            words: list[dict[str, Any]] = []
            for w in raw_words:
                w_txt = w.get("word") if isinstance(w, dict) else getattr(w, "word", "")
                w_start = w.get("start") if isinstance(w, dict) else getattr(w, "start", 0.0)
                w_end = w.get("end") if isinstance(w, dict) else getattr(w, "end", 0.0)
                if str(w_txt).strip():
                    words.append(
                        {
                            "word": str(w_txt).strip(),
                            "start": round(float(w_start or 0.0), 3),
                            "end": round(float(w_end or 0.0), 3),
                        }
                    )
            return {
                "transcript": text,
                "language": str(detected_lang),
                "duration_sec": round(duration, 2),
                "words": words,
                "model": settings.groq_whisper_model,
            }

        try:
            return await asyncio.to_thread(_call)
        except Exception as exc:
            logger.warning("Groq whisper-large-v3-turbo failed (%s): %s", type(exc).__name__, exc)
            return None

    async def chat_text(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = 768,
    ) -> Optional[str]:
        """Run fast reasoning/fallback via Groq `llama-3.3-70b-versatile`."""
        client = self._get_client()
        if client is None:
            return None

        def _call() -> str:
            messages: list[dict[str, str]] = []
            if system_instruction:
                messages.append({"role": "system", "content": system_instruction})
            messages.append({"role": "user", "content": prompt})
            resp = client.chat.completions.create(
                model=settings.groq_llm_model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return (resp.choices[0].message.content or "").strip()

        try:
            return await asyncio.to_thread(_call)
        except Exception as exc:
            logger.warning("Groq llama-3.3-70b-versatile failed (%s): %s", type(exc).__name__, exc)
            return None

    async def chat_json(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: float = 0.0,
    ) -> Optional[dict[str, Any]]:
        """Structured JSON fallback via Groq `llama-3.3-70b-versatile`."""
        raw = await self.chat_text(
            prompt=prompt + "\nReturn ONLY valid JSON with no markdown prose.",
            system_instruction=system_instruction,
            temperature=temperature,
        )
        if not raw:
            return None
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.I)
        try:
            obj = json.loads(cleaned)
            return obj if isinstance(obj, dict) else None
        except Exception:
            m = re.search(r"\{.*\}", cleaned, re.S)
            if m:
                try:
                    obj = json.loads(m.group(0))
                    return obj if isinstance(obj, dict) else None
                except Exception:
                    return None
        return None


groq_service = GroqService()
