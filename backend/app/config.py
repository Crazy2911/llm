from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_ROOT.parent
STATE_DIR = BACKEND_ROOT / ".state"
MEDIA_CACHE_DIR = STATE_DIR / "media"
ASSETS_DIR = BACKEND_ROOT / "assets"
STORY_THEMES_DIR = ASSETS_DIR / "story_themes"
DATA_DIR = Path(__file__).resolve().parent / "data"
CORPORA_DIR = BACKEND_ROOT / "data" / "corpora"
SQLITE_DB_PATH = BACKEND_ROOT / "data" / "kutumbos.db"
SAMPLE_DATA_DIR = BACKEND_ROOT / "sample_data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    demo_resilience_mode: bool = True
    external_api_timeout_sec: float = 5.0

    # Primary Multimodal LLM, Vision, Search Grounding & Embeddings (Google Gemini)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-4-hydrogen"
    gemini_vision_model: str = "gemini-3.5-flash-lite"
    gemini_embed_model: str = "gemini-embedding-001"
    maskvault_vision_assist: bool = True

    # Fast Speech STT & Fallback LLM (Groq)
    groq_api_key: str = ""
    groq_whisper_model: str = "whisper-large-v3-turbo"
    groq_llm_model: str = "llama-3.3-70b-versatile"

    # Storybook Art (Cloudflare Workers AI)
    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""

    # Optional Indic Voice Hook (Sarvam AI: Saaras V4 STT / Bulbul V4 Flash TTS)
    sarvam_api_key: str = ""

    # Hybrid Vector Store (Qdrant Cloud or automatic local disk persistence)
    qdrant_url: str = ""
    qdrant_api_key: str = ""
    qdrant_collection: str = "kutumbos_rag_chunks"

    # Persistence & Storage (Supabase Postgres/Storage with automatic local SQLite fallback)
    supabase_url: str = ""
    supabase_service_key: str = ""
    supabase_audio_bucket: str = "kutumbos-audio"
    supabase_media_bucket: str = "kutumbos-media"

    # Red-Alert Email Delivery (Resend + optional Telegram webhook)
    resend_api_key: str = ""
    resend_from_email: str = "KutumbOS Safety <onboarding@resend.dev>"
    alert_to_email: str = "rahul.sharma@example.com"
    alert_engineer_email: str = "rahul.sharma@example.com"
    alert_engineer_phone: str = "+919876543210"
    alert_neighbor_phone: str = "+919848012345"
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Family Auth HMAC Secret
    auth_secret: str = "kutumbos-v2-complete-hmac-secret-2026"

    # RAG Confidence Thresholds
    crag_score_threshold: float = 0.25

    # Demo Family Seed Coordinates
    parent_lat: float = 16.5062
    parent_lon: float = 80.6480
    parent_city: str = "Vijayawada (Kanuru)"
    engineer_lat: float = 12.9716
    engineer_lon: float = 77.5946
    engineer_city: str = "Bengaluru"

    # Production CORS (Vercel + localhost)
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001"

    @property
    def effective_alert_email(self) -> str:
        return (self.alert_to_email or self.alert_engineer_email or "rahul.sharma@example.com").strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


settings = Settings()
