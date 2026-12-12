from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional

from app.schemas import WordTimestamp


class LLMProvider(ABC):
    tool_label: str = "Local LLM-Fallback"

    @abstractmethod
    async def generate_text(
        self,
        prompt: str,
        system: str = "",
        context: Optional[dict[str, Any]] = None,
    ) -> str: ...

    @abstractmethod
    async def analyze_image(
        self,
        image_bytes: bytes,
        prompt: str,
        context: Optional[dict[str, Any]] = None,
    ) -> str: ...


class ImageGenProvider(ABC):
    tool_label: str = "Local SVG-Storybook"

    @abstractmethod
    async def generate_panel(
        self,
        title: str,
        caption: str,
        scene_prompt: str,
        panel_index: int,
    ) -> tuple[bytes, str]:
        """Returns (image_bytes, extension e.g. 'svg' or 'png')."""
        ...


class STTProvider(ABC):
    tool_label: str = "Local STT-Fallback"

    @abstractmethod
    async def transcribe_with_timestamps(
        self,
        audio_bytes: bytes,
        language: str = "en-IN",
        hint_transcript: Optional[str] = None,
    ) -> tuple[str, list[WordTimestamp]]: ...


class TTSProvider(ABC):
    tool_label: str = "Browser WebSpeech"

    @abstractmethod
    async def synthesize(
        self,
        text: str,
        language: str = "en-IN",
        filename_prefix: str = "speech",
    ) -> Optional[str]:
        """Returns URL path to audio file or None (frontend uses Web Speech API)."""
        ...


class OCRProvider(ABC):
    tool_label: str = "Local pdfplumber"

    @abstractmethod
    async def extract_text(self, file_bytes: bytes, filename: str) -> str: ...


class BlobProvider(ABC):
    tool_label: str = "Local FileStore"

    @abstractmethod
    async def save_blob(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        """Returns accessible URL or path."""
        ...


class StoreProvider(ABC):
    tool_label: str = "Local JSON-Store"

    @abstractmethod
    async def put_record(self, table: str, key: str, item: dict[str, Any]) -> None: ...


class NotifyProvider(ABC):
    tool_label: str = "Local Alert-Log"

    @abstractmethod
    async def send_red_alert(self, subject: str, message: str, recipients: list[str]) -> dict[str, Any]: ...
