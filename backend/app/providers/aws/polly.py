from __future__ import annotations

import asyncio
import uuid
from typing import Optional

from app.config import settings
from app.events import event_bus
from app.providers.aws.session import get_boto_session, track_aws_cost
from app.providers.base import BlobProvider, TTSProvider
from app.schemas import Severity


class AwsPollyTTSProvider(TTSProvider):
    """
    Amazon Polly TTS with proper Indian language handling:
      - `en-IN` / `hi-IN`: Neural voice `Kajal` (or Generative `Kiara` in ap-southeast-1 / us-east-1)
      - `te-IN` (Telugu): Cleanly falls back to Browser Web Speech API without throwing a Polly error.
    """

    tool_label = "AWS Polly"

    def __init__(self, blob_provider: BlobProvider) -> None:
        self._blob = blob_provider

    async def synthesize(
        self,
        text: str,
        language: str = "en-IN",
        filename_prefix: str = "speech",
    ) -> Optional[str]:
        # Amazon Polly does not support Telugu (te-IN) natively — clean zero-error fallback to browser TTS
        if language == "te-IN":
            await event_bus.publish(
                agent_name="KathaPulse",
                tool_used="Polly te-IN -> Browser WebSpeech",
                detail="Telugu (te-IN) cleanly routed to Browser Web Speech TTS (no Polly error).",
                severity=Severity.INFO,
                model_tier="browser-tts",
            )
            return None

        def _call() -> bytes:
            polly = get_boto_session(settings.aws_region).client("polly")
            lang_code = "hi-IN" if language == "hi-IN" else "en-IN"
            # Generative voice Kiara available in us-east-1 / ap-southeast-1 for en-IN; Neural Kajal everywhere else
            if lang_code == "en-IN" and settings.aws_region in ("us-east-1", "ap-southeast-1"):
                voice_id = "Kiara"
                engine = "generative"
            else:
                voice_id = settings.aws_polly_voice_id or "Kajal"
                engine = "neural"

            resp = polly.synthesize_speech(
                Text=text[:1500],
                OutputFormat="mp3",
                VoiceId=voice_id,
                Engine=engine,
                LanguageCode=lang_code,
            )
            track_aws_cost(0.004)
            return resp["AudioStream"].read()

        mp3_bytes = await asyncio.to_thread(_call)
        key = f"audio/{filename_prefix}_{uuid.uuid4().hex[:8]}.mp3"
        return await self._blob.save_blob(key, mp3_bytes, "audio/mpeg")
