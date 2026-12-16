from __future__ import annotations

import io
import json
import uuid
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import SAMPLE_DATA_DIR
from app.graph.seed import seed_initial_state
from app.main import app
from services import (
    cloudflare_image_service,
    edge_tts_service,
    gemini_service,
    groq_service,
    local_ocr_service,
    resend_service,
    supabase_service,
)


def test_free_frontier_services_and_health_matrix():
    # Edge-TTS voice resolution for Indian languages
    assert edge_tts_service.resolve_voice("te-IN") == "te-IN-ShrutiNeural"
    assert edge_tts_service.resolve_voice("hi-IN") == "hi-IN-SwaraNeural"
    assert edge_tts_service.resolve_voice("en-IN") == "en-IN-NeerjaNeural"

    # Bundled theme art fallback works offline
    png = cloudflare_image_service.pick_bundled_theme_png("Krishna River boat ride", 0)
    assert png is not None and len(png) > 5000

    # All unified service singletons exist
    assert gemini_service is not None
    assert groq_service is not None
    assert supabase_service is not None
    assert resend_service is not None
    assert local_ocr_service is not None

    client = TestClient(app)
    resp = client.get("/api/system/health-models")
    assert resp.status_code == 200
    data = resp.json()
    assert "$0/month" in data["stack"]
    assert data["session_cost_usd"] == 0.0
    models_text = json.dumps(data["models"])
    assert "gemini-4-hydrogen" in models_text
    assert "gemini-embedding-001" in models_text
    assert "whisper-large-v3-turbo" in models_text
    assert "llama-3.3-70b-versatile" in models_text
    assert "flux-1-schnell" in models_text
    assert "Edge-TTS" in models_text
    assert "Supabase" in models_text
    assert "Resend" in models_text


@pytest.mark.asyncio
async def test_smart_dropzone_routing_and_member_autosync():
    await seed_initial_state()
    client = TestClient(app)

    # 1. Auto-route hospital discharge PDF -> DischargeShield + auto-sync conditions/meds
    discharge_pdf = (SAMPLE_DATA_DIR / "discharge_summary_savitri.pdf").read_bytes()
    r1 = client.post(
        "/api/smart/analyze",
        files={"file": ("discharge_summary_savitri.pdf", discharge_pdf, "application/pdf")},
        data={"hint": "auto"},
    )
    assert r1.status_code == 200, r1.text
    b1 = r1.json()
    assert b1["routed_to"] == "dischargeshield"
    assert len(b1["result"]["extracted_medications"]) >= 2
    assert b1["result"].get("synced_to_member")

    # 2. Auto-route hospital bill PDF -> BillAudit
    bill_pdf = (SAMPLE_DATA_DIR / "hospital_bill_sample.pdf").read_bytes()
    r2 = client.post(
        "/api/smart/analyze",
        files={"file": ("hospital_bill_sample.pdf", bill_pdf, "application/pdf")},
        data={"hint": "auto"},
    )
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["routed_to"] == "billaudit"
    assert len(b2["result"]["flagged_items"]) >= 1

    # 3. Auto-route blank fridge photo -> CareOps refuses to hallucinate fake mock ingredients
    buf = io.BytesIO()
    Image.new("RGB", (320, 240), (240, 248, 240)).save(buf, format="JPEG")
    r3 = client.post(
        "/api/smart/analyze",
        files={"file": ("indian_fridge_photo.jpg", buf.getvalue(), "image/jpeg")},
        data={"hint": "auto"},
    )
    assert r3.status_code == 200, r3.text
    b3 = r3.json()
    assert b3["routed_to"] == "fridge"
    assert b3["result"]["status"] == "extraction_failed"
    assert b3["result"]["error"]


@pytest.mark.asyncio
async def test_family_graphrag_assistant_and_non_demo_isolation():
    await seed_initial_state()
    client = TestClient(app)

    # Demo family GraphRAG query
    r_demo = client.post("/api/graph/ask", json={"question": "What medicines does Savitri take?"})
    assert r_demo.status_code == 200, r_demo.text
    assert r_demo.json()["guardrail_passed"] is True
    assert len(r_demo.json()["answer"]) > 20

    # Non-demo signup user must NEVER receive Sharma/Savitri/Aarav data from /api/graph/ask
    signup = client.post(
        "/api/auth/signup",
        json={
            "parent_name": "Kiran Rao",
            "family_name": "Rao Family",
            "city": "Pune",
            "state": "Maharashtra",
            "email": f"kiran.rao.{uuid.uuid4().hex[:6]}@example.com",
            "password": "TestPassword123",
            "living_arrangement": "co_located",
            "members": [
                {
                    "id": "m_elder_1",
                    "role": "elder",
                    "name": "Subba Rao",
                    "age": 71,
                    "gender": "Male",
                    "city": "Pune",
                    "state": "Maharashtra",
                    "allergens": ["Soy"],
                    "conditions": ["Hypertension"],
                }
            ],
            "caregivers": [],
        },
    )
    assert signup.status_code == 200, signup.text
    token = signup.json()["token"]

    r_iso = client.post(
        "/api/graph/ask",
        headers={"Authorization": f"Bearer {token}"},
        json={"question": "Summarize my family conditions and allergens"},
    )
    assert r_iso.status_code == 200, r_iso.text
    ans = r_iso.json()["answer"].lower()
    assert "subba rao" in ans or "soy" in ans or "hypertension" in ans
    assert "savitri" not in ans and "aarav" not in ans
