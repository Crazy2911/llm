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
SAMPLE_DATA_DIR = BACKEND_ROOT / "sample_data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # =========================================================================
    # Free-Frontier ($0/month) AI & Cloud Stack (Primary in v2-free-frontier)
    # =========================================================================
    gemini_api_key: str = ""
    gemini_model: str = "gemini-4-hydrogen"
    gemini_embed_model: str = "gemini-embedding-001"

    groq_api_key: str = ""
    groq_whisper_model: str = "whisper-large-v3-turbo"
    groq_llm_model: str = "llama-3.3-70b-versatile"

    supabase_url: str = ""
    supabase_service_key: str = ""
    supabase_audio_bucket: str = "kutumbos-audio"
    supabase_media_bucket: str = "kutumbos-media"

    resend_api_key: str = ""
    resend_from_email: str = "KutumbOS Safety <onboarding@resend.dev>"

    # Qdrant Vector DB (set QDRANT_URL for Qdrant Cloud; omit for zero-setup local persistence)
    qdrant_url: str = ""
    qdrant_api_key: str = ""
    qdrant_collection: str = "kutumbos_rag_chunks"

    use_aws: bool = False
    demo_resilience_mode: bool = True
    external_api_timeout_sec: float = 4.0

    # AWS Regions & Credentials (Default ap-southeast-2 Sydney; Nova Pro/Micro auto-match apac./us./eu.)
    aws_region: str = "ap-southeast-2"
    aws_bedrock_region: str = "ap-southeast-2"
    aws_luma_region: str = "ap-southeast-2"
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_session_token: str = ""

    # SCP Service Gates (Optional opt-in for services restricted in ap-southeast-2 sandbox SCP;
    # when False, zero AccessDenied latency — routed directly through Rekognition + Nova Pro/Micro + Titan v2)
    aws_enable_textract: bool = False
    aws_enable_comprehend_medical: bool = False
    aws_enable_translate: bool = False
    aws_enable_cohere_rerank: bool = False

    # 2-Tier Amazon Bedrock Model Router (All Current Non-Retired 2026 Models)
    bedrock_fast_model_id: str = "amazon.nova-lite-v1:0"
    bedrock_micro_model_id: str = "amazon.nova-micro-v1:0"
    bedrock_model_id: str = ""
    bedrock_deep_model_id: str = ""
    bedrock_secondary_model_id: str = "anthropic.claude-sonnet-4-6"

    # Non-Retired Image & Video Gen (Stability AI + Luma Ray2)
    bedrock_image_model_id: str = "stability.stable-image-core-v1:1"
    bedrock_image_secondary_model_id: str = "stability.sd3-5-large-v1:0"
    luma_ray2_model_id: str = "luma.ray-v2:0"

    # Dense Vector Embeddings & Cross-Encoder Reranking
    bedrock_embed_model_id: str = "amazon.titan-embed-text-v2:0"
    bedrock_rerank_model_id: str = "cohere.rerank-v3-5:0"

    # Bedrock Guardrails Policy Layer
    bedrock_guardrail_id: str = ""
    bedrock_guardrail_version: str = "DRAFT"

    # Cloudflare Workers AI (Whisper STT fallback + FLUX.1-schnell Story Scene Generation)
    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""

    # Family Auth HMAC Token Secret
    auth_secret: str = "kutumbos-kanuru-family-hmac-secret-2026"

    # Hugging Face Pretrained Inference (Optional — graceful fallback when unset)
    hf_token: str = ""
    hf_audio_deepfake_model: str = "mo-thecreator/Deepfake-audio-detection"
    hf_zero_shot_model: str = "facebook/bart-large-mnli"

    bedrock_max_tokens: int = 1024
    crag_score_threshold: float = 0.35
    aws_budget_soft_cap_usd: float = 40.0

    aws_s3_bucket: str = "kutumbos-demo-1797057876"
    aws_dynamodb_prefix: str = "kutumbos_"
    aws_sns_topic_arn: str = ""
    sns_topic_arn: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    aws_polly_voice_id: str = "Kajal"
    alert_engineer_email: str = "rahul.sharma@example.com"
    alert_engineer_phone: str = "+919876543210"
    alert_neighbor_phone: str = "+919848012345"

    # Family seed coordinates
    parent_lat: float = 16.5062
    parent_lon: float = 80.6480
    parent_city: str = "Vijayawada (Kanuru)"
    engineer_lat: float = 12.9716
    engineer_lon: float = 77.5946
    engineer_city: str = "Bengaluru"

    # Production CORS (comma-separated ALLOWED_ORIGINS env var + Amplify regex)
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001"

    @property
    def effective_nova_pro_model_id(self) -> str:
        """Auto-select region-matched Bedrock Nova Pro cross-region inference profile."""
        explicit = (self.bedrock_deep_model_id or self.bedrock_model_id or "").strip()
        reg = (self.aws_bedrock_region or self.aws_region or "us-west-2").lower()
        if reg.startswith("us-"):
            region_default = "us.amazon.nova-pro-v1:0"
        elif reg.startswith("eu-"):
            region_default = "eu.amazon.nova-pro-v1:0"
        elif reg.startswith("ap-"):
            region_default = "apac.amazon.nova-pro-v1:0"
        else:
            region_default = "us.amazon.nova-pro-v1:0"

        if not explicit:
            return region_default
        # Guard against cross-region Nova Pro mismatch (e.g. apac.* profile accidentally sent to us-west-2)
        if "amazon.nova-pro" in explicit:
            return region_default
        return explicit

    @property
    def effective_nova_micro_model_id(self) -> str:
        """Auto-select region-matched Bedrock Nova Micro cross-region inference profile."""
        reg = (self.aws_bedrock_region or self.aws_region or "ap-southeast-2").lower()
        if reg.startswith("ap-"):
            return "apac.amazon.nova-micro-v1:0"
        if reg.startswith("eu-"):
            return "eu.amazon.nova-micro-v1:0"
        if reg.startswith("us-"):
            return "us.amazon.nova-micro-v1:0"
        return self.bedrock_micro_model_id

    @property
    def use_textract_api(self) -> bool:
        return bool(self.use_aws and self.aws_enable_textract)

    @property
    def use_comprehend_medical_api(self) -> bool:
        return bool(self.use_aws and self.aws_enable_comprehend_medical)

    @property
    def use_translate_api(self) -> bool:
        return bool(self.use_aws and self.aws_enable_translate)

    @property
    def use_cohere_rerank_api(self) -> bool:
        return bool(self.use_aws and self.aws_enable_cohere_rerank)

    @property
    def effective_sns_topic_arn(self) -> str:
        return self.sns_topic_arn or self.aws_sns_topic_arn

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


settings = Settings()
