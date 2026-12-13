from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.config import settings
from app.providers.base import (
    BlobProvider,
    ImageGenProvider,
    LLMProvider,
    NotifyProvider,
    OCRProvider,
    STTProvider,
    StoreProvider,
    TTSProvider,
)
from app.providers.local.watercolor_themes import WatercolorStorybookProvider
from app.providers.local.io_providers import (
    LocalBlobProvider,
    LocalNotifyProvider,
    LocalOCRProvider,
    LocalSTTProvider,
    LocalStoreProvider,
    LocalTTSProvider,
)
from app.providers.local.llm_templates import LocalLLMProvider


@dataclass
class ProviderBundle:
    llm: LLMProvider
    image_gen: ImageGenProvider
    stt: STTProvider
    tts: TTSProvider
    ocr: OCRProvider
    blob: BlobProvider
    store: StoreProvider
    notify: NotifyProvider

    # Optional AWS primary providers (populated when USE_AWS=true in Phase 3)
    aws_llm: Optional[LLMProvider] = None
    aws_image_gen: Optional[ImageGenProvider] = None
    aws_stt: Optional[STTProvider] = None
    aws_tts: Optional[TTSProvider] = None
    aws_ocr: Optional[OCRProvider] = None
    aws_blob: Optional[BlobProvider] = None
    aws_store: Optional[StoreProvider] = None
    aws_notify: Optional[NotifyProvider] = None


def build_providers() -> ProviderBundle:
    local_blob = LocalBlobProvider()
    bundle = ProviderBundle(
        llm=LocalLLMProvider(),
        image_gen=WatercolorStorybookProvider(),
        stt=LocalSTTProvider(),
        tts=LocalTTSProvider(),
        ocr=LocalOCRProvider(),
        blob=local_blob,
        store=LocalStoreProvider(),
        notify=LocalNotifyProvider(),
    )
    if settings.use_aws:
        try:
            from app.providers.aws.registry import attach_aws_providers

            attach_aws_providers(bundle)
        except Exception:
            # Graceful fallback: keep local providers active
            pass
    return bundle


providers = build_providers()
