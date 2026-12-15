from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)

EDGE_VOICE_MAP: dict[str, str] = {
    "te-IN": "te-IN-ShrutiNeural",
    "te": "te-IN-ShrutiNeural",
    "hi-IN": "hi-IN-SwaraNeural",
    "hi": "hi-IN-SwaraNeural",
    "en-IN": "en-IN-NeerjaNeural",
    "en": "en-IN-NeerjaNeural",
}


class EdgeTTSService:
    """
    Zero-cost neural speech synthesis via `edge-tts`:
      - Telugu: te-IN-ShrutiNeural
      - Hindi:  hi-IN-SwaraNeural
      - English (India): en-IN-NeerjaNeural
    """

    @staticmethod
    def resolve_voice(language: str = "en-IN") -> str:
        if language in EDGE_VOICE_MAP:
            return EDGE_VOICE_MAP[language]
        prefix = (language or "en").split("-")[0].lower()
        return EDGE_VOICE_MAP.get(prefix, "en-IN-NeerjaNeural")

    async def synthesize_mp3(self, text: str, language: str = "en-IN", rate: str = "-4%") -> Optional[bytes]:
        cleaned = (text or "").strip()
        if not cleaned:
            return None
        voice = self.resolve_voice(language)
        try:
            import edge_tts

            comm = edge_tts.Communicate(text=cleaned[:1200], voice=voice, rate=rate)
            chunks: list[bytes] = []
            async for chunk in comm.stream():
                if chunk.get("type") == "audio" and chunk.get("data"):
                    chunks.append(chunk["data"])
            data = b"".join(chunks)
            return data if len(data) > 256 else None
        except Exception as exc:
            logger.warning("Edge-TTS failed for voice=%s (%s): %s", voice, type(exc).__name__, exc)
            return None


edge_tts_service = EdgeTTSService()
