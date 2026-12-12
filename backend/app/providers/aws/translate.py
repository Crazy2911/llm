from __future__ import annotations

import asyncio

from app.config import settings
from app.providers.aws.session import get_boto_session, track_aws_cost


LANG_SHORT = {"en-IN": "en", "hi-IN": "hi", "te-IN": "te", "en": "en", "hi": "hi", "te": "te"}
LANG_NAMES = {"en": "English", "hi": "Hindi (Devanagari script, warm respectful tone)", "te": "Telugu (Telugu script, warm respectful tone)"}


class AwsTranslateProvider:
    """
    Vernacular English / Hindi / Telugu Translator:
      - Default in ap-southeast-2 (zero AccessDenied latency): live Amazon Bedrock Nova Micro
        (`apac.amazon.nova-micro-v1:0`) via Converse API.
      - Optional Amazon Translate path when `AWS_ENABLE_TRANSLATE=true`.
    """

    tool_label = "AWS Bedrock Nova Micro Translate"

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

        if not settings.use_translate_api:
            def _call_nova_micro() -> str:
                br = get_boto_session(settings.aws_bedrock_region).client("bedrock-runtime")
                model_id = settings.effective_nova_micro_model_id
                tgt_name = LANG_NAMES.get(tgt, tgt)
                resp = br.converse(
                    modelId=model_id,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {
                                    "text": (
                                        f"Translate the following family caregiving message into natural, warm {tgt_name}. "
                                        "Return ONLY the translated text with no quotes or explanation:\n\n"
                                        f"{text[:2500]}"
                                    )
                                }
                            ],
                        }
                    ],
                    inferenceConfig={"maxTokens": 512, "temperature": 0.1},
                )
                track_aws_cost(0.00005)
                blocks = resp.get("output", {}).get("message", {}).get("content", [])
                out = "".join(b.get("text", "") for b in blocks if "text" in b).strip()
                return out or text

            try:
                translated = await asyncio.to_thread(_call_nova_micro)
                return translated, f"Bedrock Nova Micro Translate ({settings.effective_nova_micro_model_id})"
            except Exception:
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
