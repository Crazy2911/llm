from __future__ import annotations

import asyncio

from app.config import settings
from app.providers.aws.session import get_boto_session, track_aws_cost


LANG_SHORT = {"en-IN": "en", "hi-IN": "hi", "te-IN": "te", "en": "en", "hi": "hi", "te": "te"}


class AwsTranslateProvider:
    """Amazon Translate for seamless English / Hindi / Telugu vernacular localization."""

    tool_label = "AWS Translate"

    async def translate(
        self,
        text: str,
        target_lang: str,
        source_lang: str = "en",
    ) -> tuple[str, str]:
        src = LANG_SHORT.get(source_lang, "en")
        tgt = LANG_SHORT.get(target_lang, "en")
        if src == tgt or not text.strip():
            return text, "No-Op"

        if not settings.use_aws:
            return text, "Local Vernacular Fallback"

        def _call() -> str:
            tr = get_boto_session(settings.aws_region).client("translate")
            resp = tr.translate_text(
                Text=text[:4500],
                SourceLanguageCode=src,
                TargetLanguageCode=tgt,
            )
            track_aws_cost(0.0002)
            return str(resp.get("TranslatedText", text))

        try:
            translated = await asyncio.to_thread(_call)
            return translated, "AWS Translate"
        except Exception:
            return text, "Local Vernacular Fallback"


translate_provider = AwsTranslateProvider()
