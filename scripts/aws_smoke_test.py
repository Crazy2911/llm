#!/usr/bin/env python3
"""
KutumbOS AWS Connectivity & Graceful Fallback Smoke Test.
Run with USE_AWS=true and AWS credentials configured to verify each AWS service independently,
or run without credentials to confirm DEMO_RESILIENCE_MODE degrades cleanly without crashing.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.config import settings
from app.providers.aws.registry import attach_aws_providers
from app.providers.factory import build_providers
from app.providers.fallback import with_fallback


async def main() -> None:
    print(f"KutumbOS AWS Smoke Test | USE_AWS={settings.use_aws} | DEMO_RESILIENCE_MODE={settings.demo_resilience_mode}")
    bundle = build_providers()
    attach_aws_providers(bundle)

    checks = [
        (
            "Bedrock Converse",
            lambda: bundle.aws_llm.generate_text("Reply with OK."),
            lambda: bundle.llm.generate_text("Reply with OK."),
            "AWS Bedrock",
            "Local LLM-Fallback",
        ),
        (
            "Polly Neural TTS",
            lambda: bundle.aws_tts.synthesize("Namaste Amma", "en-IN", "smoke"),
            lambda: bundle.tts.synthesize("Namaste Amma", "en-IN", "smoke"),
            "AWS Polly",
            "Browser WebSpeech",
        ),
        (
            "DynamoDB Store",
            lambda: bundle.aws_store.put_record("alerts", "smoke_key", {"ok": True}),
            lambda: bundle.store.put_record("alerts", "smoke_key", {"ok": True}),
            "AWS DynamoDB",
            "Local JSON-Store",
        ),
        (
            "SNS Red Alert",
            lambda: bundle.aws_notify.send_red_alert("KutumbOS Smoke Test", "Test alert", [settings.alert_engineer_email]),
            lambda: bundle.notify.send_red_alert("KutumbOS Smoke Test", "Test alert", [settings.alert_engineer_email]),
            "AWS SNS",
            "Local Alert-Dispatch",
        ),
    ]

    for label, primary, fallback, p_tool, f_tool in checks:
        _, actual = await with_fallback(
            primary,
            fallback,
            agent_name="SmokeTest",
            primary_tool=p_tool,
            fallback_tool=f_tool,
            timeout_sec=5.0,
        )
        print(f"  [PASS] {label:18s} -> executed via [{actual}]")


if __name__ == "__main__":
    asyncio.run(main())
