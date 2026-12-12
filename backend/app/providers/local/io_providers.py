from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any, Optional

import pdfplumber

from app.cognitive.metrics import synthesize_word_timestamps
from app.config import STATE_DIR
from app.providers.base import (
    BlobProvider,
    NotifyProvider,
    OCRProvider,
    STTProvider,
    StoreProvider,
    TTSProvider,
)
from app.schemas import WordTimestamp


class LocalSTTProvider(STTProvider):
    tool_label = "Local STT-Timestamps"

    async def transcribe_with_timestamps(
        self,
        audio_bytes: bytes,
        language: str = "en-IN",
        hint_transcript: Optional[str] = None,
    ) -> tuple[str, list[WordTimestamp]]:
        text = hint_transcript or (
            "Um... wait, let me remember that thing by the Krishna river. "
            "We took the boat, yes that boat, for little Ravi... um I mean Aarav."
        )
        words = synthesize_word_timestamps(
            text,
            base_gap_sec=0.14,
            pre_noun_pause_sec=0.45,
            long_pause_prob=0.18,
            long_pause_sec=0.85,
            seed=len(text) + 11,
        )
        return text, words


class LocalTTSProvider(TTSProvider):
    tool_label = "Browser WebSpeech"

    async def synthesize(
        self,
        text: str,
        language: str = "en-IN",
        filename_prefix: str = "speech",
    ) -> Optional[str]:
        # Browser Web Speech API synthesizes live in the user's browser locally
        return None


class LocalOCRProvider(OCRProvider):
    tool_label = "Local pdfplumber"

    async def extract_text(self, file_bytes: bytes, filename: str) -> str:
        lower = filename.lower()
        if lower.endswith(".pdf"):
            parts: list[str] = []
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                for page in pdf.pages:
                    txt = page.extract_text() or ""
                    if txt.strip():
                        parts.append(txt)
            return "\n".join(parts)
        try:
            return file_bytes.decode("utf-8", errors="ignore")
        except Exception:
            return ""


class LocalBlobProvider(BlobProvider):
    tool_label = "Local FileStore"

    def __init__(self, root: Optional[Path] = None) -> None:
        self.root = root or (STATE_DIR / "blobs")
        self.root.mkdir(parents=True, exist_ok=True)

    async def save_blob(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        safe_key = key.lstrip("/")
        dest = self.root / safe_key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return f"/api/media/blobs/{safe_key}"


class LocalStoreProvider(StoreProvider):
    tool_label = "Local JSON-Store"

    def __init__(self, root: Optional[Path] = None) -> None:
        self.root = root or (STATE_DIR / "tables")
        self.root.mkdir(parents=True, exist_ok=True)

    async def put_record(self, table: str, key: str, item: dict[str, Any]) -> None:
        path = self.root / f"{table}.json"
        records: dict[str, Any] = {}
        if path.exists():
            try:
                records = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                records = {}
        records[key] = item
        path.write_text(json.dumps(records, indent=2, default=str), encoding="utf-8")


class LocalNotifyProvider(NotifyProvider):
    tool_label = "Local Alert-Dispatch"

    async def send_red_alert(
        self, subject: str, message: str, recipients: list[str]
    ) -> dict[str, Any]:
        from app.config import settings

        if settings.telegram_bot_token and settings.telegram_chat_id:
            try:
                from app.providers.aws.storage_notify import send_telegram_webhook

                tg = await send_telegram_webhook(subject, message)
                if tg:
                    return {
                        "delivered": True,
                        "channel": "telegram-webhook",
                        "subject": subject,
                        "recipients": recipients,
                        "telegram": tg,
                        "preview": message[:160],
                    }
            except Exception:
                pass
        return {
            "delivered": True,
            "channel": "local-mission-control",
            "subject": subject,
            "recipients": recipients,
            "preview": message[:160],
        }
