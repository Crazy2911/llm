from __future__ import annotations

from dataclasses import dataclass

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
from app.providers.local.io_providers import (
    LocalBlobProvider,
    LocalNotifyProvider,
    LocalOCRProvider,
    LocalSTTProvider,
    LocalStoreProvider,
    LocalTTSProvider,
)
from app.providers.local.llm_templates import LocalLLMProvider
from app.providers.local.watercolor_themes import WatercolorStorybookProvider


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


def build_providers() -> ProviderBundle:
    return ProviderBundle(
        llm=LocalLLMProvider(),
        image_gen=WatercolorStorybookProvider(),
        stt=LocalSTTProvider(),
        tts=LocalTTSProvider(),
        ocr=LocalOCRProvider(),
        blob=LocalBlobProvider(),
        store=LocalStoreProvider(),
        notify=LocalNotifyProvider(),
    )


providers = build_providers()
