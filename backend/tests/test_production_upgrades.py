from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.agents.maskvault import maskvault_agent
from app.agents.sarkarihaq import sarkari_haq_agent
from app.config import BACKEND_ROOT, REPO_ROOT, SAMPLE_DATA_DIR, settings
from app.events import event_bus
from app.graph.seed import app_state, seed_initial_state
from app.graph.vector_rag import crag_retrieve_and_grade
from app.main import app
from app.providers.guardrails import enforce_guardrail, evaluate_policy_guard_sync
from mcp_server import MCP_TOOL_REGISTRY, invoke_mcp_tool
from services.tts_service import EDGE_VOICE_MAP, edge_tts_service


def test_zero_aws_and_zero_retired_bedrock_models():
    """Confirm zero boto3/AWS imports and zero retired Bedrock model references remain."""
    files_to_check = [
        REPO_ROOT / ".env.example",
        *list((BACKEND_ROOT / "app").rglob("*.py")),
        *list((BACKEND_ROOT / "agents").rglob("*.py")),
        *list((BACKEND_ROOT / "rag").rglob("*.py")),
        *list((BACKEND_ROOT / "services").rglob("*.py")),
        *list((BACKEND_ROOT / "db").rglob("*.py")),
    ]
    for path in files_to_check:
        text = path.read_text(encoding="utf-8").lower()
        assert "nova-canvas" not in text, f"Retired nova-canvas found in {path}"
        assert "nova-reel" not in text, f"Retired nova-reel found in {path}"
        assert "claude-3-5-sonnet" not in text, f"Retired claude-3-5-sonnet found in {path}"
        assert "import boto3" not in text, f"AWS boto3 import found in {path}"
        assert "from app.providers.aws" not in text, f"Deleted AWS provider import found in {path}"

    assert settings.gemini_model == "gemini-4-hydrogen"
    assert settings.gemini_embed_model == "gemini-embedding-001"
    assert settings.groq_whisper_model == "whisper-large-v3-turbo"
    assert settings.groq_llm_model == "llama-3.3-70b-versatile"


@pytest.mark.asyncio
async def test_vector_graphrag_reranker_and_crag_abstain():
    await seed_initial_state()
    event_bus.clear()

    res = await crag_retrieve_and_grade(
        app_state.kg,
        query="Furosemide Lasix diuretic hypertension Vijayawada",
        agent_name="TestRAG",
        top_k_initial=10,
        top_n_final=3,
    )
    assert res["abstained"] is False
    assert len(res["results"]) == 3
    assert res["top_score"] >= settings.crag_score_threshold
    assert any("Reranker" in e.tool_used for e in event_bus.history)
    assert any("Vector GraphRAG" in e.tool_used or "Gemini-Embed" in e.tool_used for e in event_bus.history)
    # Confirm span telemetry populated
    assert all(e.trace_id for e in event_bus.history)
    assert all(e.model_tier for e in event_bus.history)


@pytest.mark.asyncio
async def test_guardrail_blocks_autonomous_diagnosis_and_passes_safe():
    bad = evaluate_policy_guard_sync(
        "The patient is diagnosed with Alzheimer's and should increase your dose to 80mg.",
        context_snippets=["speech screening"],
    )
    assert bad.passed is False
    assert "AUTONOMOUS_DIAGNOSIS" in bad.interventions
    assert "AUTONOMOUS_PRESCRIPTION" in bad.interventions
    assert "diagnosed with alzheimer" not in bad.sanitized_text.lower()

    event_bus.clear()
    good = await enforce_guardrail(
        "Non-diagnostic longitudinal speech screening support for Savitri Devi — share with Dr. Srinivas Rao.",
        agent_name="KathaPulse",
        context_snippets=["Savitri Devi", "speech screening", "Dr. Srinivas Rao"],
    )
    assert good.passed is True
    assert any("Guardrail PASS: Non-Diagnostic & Grounded" in e.tool_used for e in event_bus.history)


def test_telugu_hindi_english_edgetts_voice_map():
    assert EDGE_VOICE_MAP["te-IN"] == "te-IN-ShrutiNeural"
    assert EDGE_VOICE_MAP["hi-IN"] == "hi-IN-SwaraNeural"
    assert EDGE_VOICE_MAP["en-IN"] == "en-IN-NeerjaNeural"
    assert edge_tts_service is not None


@pytest.mark.asyncio
async def test_mcp_tools_and_a2a_agent_card():
    await seed_initial_state()
    assert set(MCP_TOOL_REGISTRY.keys()) == {
        "check_drug_interaction",
        "get_weather_hazard",
        "query_family_graph",
        "match_govt_schemes",
    }
    drug = await invoke_mcp_tool("check_drug_interaction", drug_a="Furosemide", drug_b="Furosemide")
    assert drug["duplicate_salt"] is True

    schemes = await invoke_mcp_tool("match_govt_schemes", query="Ayushman Bharat 70+")
    assert len(schemes["schemes"]) >= 1

    client = TestClient(app)
    card_resp = client.get("/.well-known/agent.json")
    assert card_resp.status_code == 200
    card = card_resp.json()
    assert len(card["skills"]) == 8
    assert "check_drug_interaction" in card["capabilities"]["mcp_tools"]


@pytest.mark.asyncio
async def test_live_scheme_web_ingestion_and_dynamic_image_bbox_redaction():
    await seed_initial_state()
    event_bus.clear()

    # Live web ingestion (uses resilient snapshot if portal blocks/times out)
    ingested = await sarkari_haq_agent.refresh_live_scheme_portal(
        url="https://www.india.gov.in/spotlight/ayushman-bharat-pradhan-mantri-jan-arogya-yojana"
    )
    assert ingested["chars_indexed"] > 100
    assert app_state.kg.get_node(ingested["node_id"]) is not None
    assert any("Live Web Scraper -> GraphRAG Indexed" in e.tool_used for e in event_bus.history)

    # Real dynamic word-bbox image redaction (no hardcoded static rectangles)
    rx_bytes = (SAMPLE_DATA_DIR / "prescription_strip.png").read_bytes()
    known_rx = (
        "Patient: Savitri Devi Sharma  Age: 72F\n"
        "Aadhaar: 4829 7310 6542  PAN: ABZPS7291K\n"
        "Phone: +91 98480 55123  MRN: MRN-VJA-908412\n"
        "Address: 14-2-88 Kanuru, Vijayawada  Email: savitri.kanuru@example.com\n"
        "Rx — DISCHARGE MEDICATIONS:\n"
        "1. Tab. Frusenex 40mg (Furosemide)"
    )
    txt_red = maskvault_agent.redact_text_sync(known_rx)
    before_b64, after_b64, matched_boxes, engine = maskvault_agent.redact_image_bytes(
        rx_bytes, token_map=txt_red.token_map, known_text=known_rx
    )
    assert before_b64 != after_b64
    assert len(matched_boxes) >= 3
    assert "OCR" in engine or "BBox" in engine


@pytest.mark.asyncio
async def test_pdf_downloads_and_india_safe_alert_channels(monkeypatch):
    await seed_initial_state()
    client = TestClient(app)

    # 1. Verify Neurologist Speech-Drift Brief PDF is a valid PDF document
    pdf_resp = client.get("/api/kathapulse/brief.pdf")
    assert pdf_resp.status_code == 200
    assert "application/pdf" in pdf_resp.headers.get("content-type", "")
    assert pdf_resp.content.startswith(b"%PDF-")
    assert len(pdf_resp.content) > 1200

    # 2. Verify India-safe Resend / Telegram / Local fallback config
    from app.providers.local.io_providers import LocalNotifyProvider

    monkeypatch.setattr(settings, "resend_api_key", "")
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    monkeypatch.setattr(settings, "telegram_chat_id", "")
    local_res = await LocalNotifyProvider().send_red_alert("Test", "Body", ["rahul@example.com"])
    assert local_res["delivered"] is True
    assert local_res["channel"] == "local-mission-control"
