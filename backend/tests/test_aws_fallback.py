from __future__ import annotations

import pytest
from app.config import settings
from app.events import event_bus
from app.providers.aws.registry import attach_aws_providers
from app.providers.factory import build_providers
from app.providers.fallback import with_fallback


@pytest.mark.asyncio
async def test_aws_registry_and_graceful_fallback(monkeypatch):
    monkeypatch.setattr(settings, "use_aws", True)
    monkeypatch.setattr(settings, "demo_resilience_mode", True)
    monkeypatch.setattr(settings, "aws_access_key_id", "INVALID_DEMO_KEY")
    monkeypatch.setattr(settings, "aws_secret_access_key", "INVALID_DEMO_SECRET")

    bundle = build_providers()
    attach_aws_providers(bundle)
    assert bundle.aws_llm is not None
    assert bundle.aws_image_gen is not None
    assert bundle.aws_stt is not None
    assert bundle.aws_tts is not None
    assert bundle.aws_ocr is not None
    assert bundle.aws_blob is not None
    assert bundle.aws_store is not None
    assert bundle.aws_notify is not None

    event_bus.clear()
    res, actual_tool = await with_fallback(
        lambda: bundle.aws_llm.generate_text("Hello"),
        lambda: bundle.llm.generate_text("Hello"),
        agent_name="KathaPulse",
        primary_tool="AWS Bedrock",
        fallback_tool="Local LLM-Fallback",
        timeout_sec=3.0,
    )
    assert isinstance(res, str) and len(res) > 0
    assert actual_tool == "Local LLM-Fallback"
    assert any(e.status == "fallback" for e in event_bus.history)
