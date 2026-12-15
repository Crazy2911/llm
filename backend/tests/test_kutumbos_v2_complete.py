from __future__ import annotations

import uuid
import pytest
from fastapi.testclient import TestClient

from app.config import BACKEND_ROOT
from app.main import app
from rag.engine import rag_engine

client = TestClient(app)


def _create_isolated_family() -> tuple[dict[str, str], dict]:
    email = f"isolated_{uuid.uuid4().hex[:8]}@kutumbos.test"
    resp = client.post(
        "/api/auth/signup",
        json={
            "parent_name": "Meera Nair",
            "family_name": "Nair Family Home",
            "city": "Kochi",
            "state": "Kerala",
            "email": email,
            "password": "securepassword123",
            "living_arrangement": "co_located",
            "members": [
                {
                    "id": "nair_elder_1",
                    "role": "elder",
                    "name": "Kamala Nair",
                    "age": 74,
                    "gender": "Female",
                    "blood_group": "A+",
                    "city": "Kochi",
                    "state": "Kerala",
                    "allergens": ["Shellfish"],
                    "conditions": ["Hypertension"],
                },
                {
                    "id": "nair_child_1",
                    "role": "child",
                    "name": "Dev Nair",
                    "age": 8,
                    "gender": "Male",
                    "blood_group": "O+",
                    "city": "Kochi",
                    "state": "Kerala",
                    "allergens": ["Cashew", "Sesame"],
                    "conditions": [],
                    "grade": "Grade 3",
                },
            ],
            "caregivers": [
                {"name": "Dr. Menon", "role": "Family Doctor", "phone": "+91 98470 00112"},
            ],
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return {"Authorization": f"Bearer {data['token']}"}, data["profile"]


# ---------------------------------------------------------------------------
# CHECK 1: Zero AWS Imports & Zero Retired Bedrock Model IDs
# ---------------------------------------------------------------------------
def test_check_01_zero_aws_imports_and_retired_models():
    for folder in ("app", "agents", "rag", "services", "db"):
        for py in (BACKEND_ROOT / folder).rglob("*.py"):
            src = py.read_text(encoding="utf-8")
            assert "import boto3" not in src, f"Found boto3 in {py}"
            assert "from app.providers.aws" not in src, f"Found providers.aws in {py}"
            low = src.lower()
            assert "nova-canvas" not in low, f"Retired nova-canvas in {py}"
            assert "nova-reel" not in low, f"Retired nova-reel in {py}"
            assert "claude-3-5-sonnet" not in low, f"Retired claude-3-5-sonnet in {py}"
    assert not (BACKEND_ROOT / "app" / "providers" / "aws").exists()


# ---------------------------------------------------------------------------
# CHECK 2: Strict is_demo == False Zero-Leakage Isolation across All Modules
# ---------------------------------------------------------------------------
def test_check_02_strict_is_demo_zero_leakage():
    headers, profile = _create_isolated_family()
    assert profile["is_demo"] is False
    forbidden = ["savitri", "kanuru", "aarav", "frusenex", "lasix", "lakshmi", "school van #4"]

    endpoints = [
        ("GET", "/api/family", None),
        ("GET", "/api/labs/trends/nair_elder_1", None),
        ("GET", "/api/vault/expiries", None),
        ("GET", "/api/doses/today", None),
        ("GET", "/api/kathapulse/storybooks", None),
        ("GET", "/api/briefing/daily?lang=en&audio=false", None),
        ("GET", "/api/emergency/ice/nair_elder_1", None),
        ("GET", "/api/smritiguard/alerts", None),
        ("GET", "/api/smritiguard/cards", None),
        ("POST", "/api/rag/query", {"question": "Summarize my family alerts and medicines"}),
    ]
    for method, url, payload in endpoints:
        r = client.get(url, headers=headers) if method == "GET" else client.post(url, json=payload, headers=headers)
        assert r.status_code == 200, f"{method} {url} failed: {r.text}"
        blob = r.text.lower()
        for word in forbidden:
            assert word not in blob, f"Demo leak '{word}' in {method} {url}: {blob[:300]}"


# ---------------------------------------------------------------------------
# CHECK 3: MaskVault PII Scrubbing (Aadhaar, PAN, Phone, Bank Account, Name)
# ---------------------------------------------------------------------------
def test_check_03_maskvault_pii_scrubbing_before_indexing():
    headers, _ = _create_isolated_family()
    secret_text = (
        "Patient: Rajeshwari Verma\n"
        "Aadhaar: 4829 7310 6542\n"
        "PAN: ABZPS7291K\n"
        "Phone: +91 98480 55123\n"
        "Bank Account: 12345678901234\n"
        "Policy: Star Senior Citizen Health Insurance — Coverage Rs 5,00,000, Expiry 2027-01-15."
    )
    r = client.post(
        "/api/vault/upload",
        headers=headers,
        data={"raw_text": secret_text, "category": "Health Insurance", "filename": "star_health_test.txt"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["pii_scrubbed"] >= 3
    summary = str(body["item"].get("summary", ""))
    assert "4829 7310 6542" not in summary
    assert "ABZPS7291K" not in summary
    assert "12345678901234" not in summary


# ---------------------------------------------------------------------------
# CHECK 4: Hybrid Qdrant + BM25 + FlashRank Returns Ranked [Source N] Citations
# ---------------------------------------------------------------------------
def test_check_04_hybrid_retrieval_and_mandatory_citations():
    r = client.post(
        "/api/rag/query",
        json={"question": "What are the clinical risks of taking Lasix and Frusenex together?"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["pipeline_trace"]["refused"] is False
    assert len(body["sources"]) >= 1
    assert any("[Source" in body["answer_markdown"] or s["citation_ids"] for s in body["answer_sentences"])
    assert body["sources"][0]["rerank_score"] > 0.0


# ---------------------------------------------------------------------------
# CHECK 5: Hallucination Refusal Gate (General RAG + StudyBuddy Off-Syllabus)
# ---------------------------------------------------------------------------
def test_check_05_hallucination_refusal_and_studybuddy():
    # Out-of-context general RAG query -> refused
    r1 = client.post(
        "/api/rag/query",
        json={"question": "What is the exact FIFA World Cup 2098 winning goalkeeper shoe size in Antarctica?"},
    )
    assert r1.status_code == 200
    assert r1.json()["pipeline_trace"]["refused"] is True

    # StudyBuddy off-syllabus question -> refused
    r2 = client.post(
        "/api/studybuddy/ask",
        json={"question": "What is the current NSE stock price of Infosys and Bitcoin today?"},
    )
    assert r2.status_code == 200
    assert r2.json()["pipeline_trace"]["refused"] is True

    # StudyBuddy in-syllabus NCERT Water Cycle question -> cited answer
    r3 = client.post(
        "/api/studybuddy/ask",
        json={"question": "How does evaporation and condensation work in the Water Cycle?"},
    )
    assert r3.status_code == 200
    b3 = r3.json()
    assert b3["pipeline_trace"]["refused"] is False
    assert len(b3["sources"]) >= 1

    # StudyBuddy 5-question cited quiz
    r4 = client.post("/api/studybuddy/quiz", json={"topic": "Water Cycle and Photosynthesis"})
    assert r4.status_code == 200
    b4 = r4.json()
    assert b4["refused"] is False
    assert len(b4["questions"]) == 5
    assert all("[Source" in q["citation"] for q in b4["questions"])


# ---------------------------------------------------------------------------
# CHECK 6: LabPulse Chronological HbA1c Trends + Pre-Doctor Brief PDF
# ---------------------------------------------------------------------------
def test_check_06_labpulse_trends_and_doctor_brief_pdf():
    r = client.get("/api/labs/trends/grandparent_savitri")
    assert r.status_code == 200, r.text
    body = r.json()
    hba1c = next((s for s in body["series"] if s["test_name"] == "HbA1c"), None)
    assert hba1c is not None
    assert len(hba1c["points"]) >= 3
    assert hba1c["direction"] == "rising"
    assert hba1c["points"][-1]["value"] > hba1c["points"][0]["value"]
    assert body["rag_grounding"] is not None

    pdf = client.get("/api/labs/doctor-brief/grandparent_savitri")
    assert pdf.status_code == 200
    assert "application/pdf" in pdf.headers.get("content-type", "")
    assert pdf.content.startswith(b"%PDF-")
    assert len(pdf.content) > 1000


# ---------------------------------------------------------------------------
# CHECK 7: MedGraph Duplicate Salt (Lasix + Frusenex) + Auto-Sync to Dose & ICE
# ---------------------------------------------------------------------------
def test_check_07_medgraph_duplicate_salt_and_dose_ice_sync():
    r = client.post("/api/discharge/analyze", data={"use_sample": "true"})
    assert r.status_code == 200, r.text
    body = r.json()
    salts = [d["generic_salt"].lower() for d in body.get("duplicate_salts", [])]
    assert any("furosemide" in s for s in salts)

    doses = client.get("/api/doses/today")
    assert doses.status_code == 200
    dj = doses.json()
    assert len(dj["medications"]) >= 1
    assert dj["total_doses"] >= 1

    ice = client.get("/api/emergency/ice/grandparent_savitri")
    assert ice.status_code == 200
    assert len(ice.json()["critical_medications"]) >= 1


# ---------------------------------------------------------------------------
# CHECK 8: KavachScam Telugu/Tenglish Coercion -> RED Block citing MHA I4C
# ---------------------------------------------------------------------------
def test_check_08_kavachscam_telugu_block_and_benign_safe():
    scam = client.post(
        "/api/kavach/analyze",
        data={
            "transcript": "Nenu CBI police officer matladutunnanu, arrest warrant undi, ventane OTP cheppi UPI dabbulu pampinchu!",
            "language": "te-IN",
        },
    )
    assert scam.status_code == 200, scam.text
    sb = scam.json()
    assert sb["is_scam_blocked"] is True
    assert sb["combined_risk"] >= 80
    assert sb.get("rag_grounding") and len(sb["rag_grounding"]["sources"]) >= 1

    benign = client.post(
        "/api/kavach/analyze",
        data={"transcript": "Namaste Amma, how are you? Did you have lunch today?", "language": "en-IN"},
    )
    assert benign.status_code == 200
    bb = benign.json()
    assert bb["is_scam_blocked"] is False
    assert bb["combined_risk"] < 50


# ---------------------------------------------------------------------------
# CHECK 9: SarkariHaq AP/KA Scheme Matching & Zero Leading '-' Dashes
# ---------------------------------------------------------------------------
def test_check_09_sarkarihaq_matching_and_clean_bullets():
    r = client.post("/api/sarkari/schemes", json={"age": 72, "state": "Andhra Pradesh", "role": "elder"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["schemes"]) >= 1
    for sch in body["schemes"]:
        for step in sch.get("action_steps") or []:
            assert not str(step).lstrip().startswith("- "), f"Leading dash in step: {step}"


# ---------------------------------------------------------------------------
# CHECK 10: CareOps Blocks Saved Member Allergens & Cites ICMR-NIN
# ---------------------------------------------------------------------------
def test_check_10_careops_blocks_member_allergens_and_cites_icmr():
    headers, _ = _create_isolated_family()
    r = client.post(
        "/api/kitchen/plan",
        headers=headers,
        json={"ingredients": ["Paneer", "Palak", "Cashew chutney", "Moong Dal", "Curd", "Chapati"]},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body.get("allergen_alert") and "cashew" in body["allergen_alert"].lower()
    assert body.get("rag_grounding") and len(body["rag_grounding"]["sources"]) >= 1


# ---------------------------------------------------------------------------
# CHECK 11: SmritiGuard Memory Anchor, Cognitive Logs & Safe-Return QR on ICE
# ---------------------------------------------------------------------------
def test_check_11_smritiguard_memory_anchor_logs_and_safe_return_qr():
    # Ask twice with force_sundowning to create repetition cluster + sundowning log
    q = {"question": "Who is Rahul and when is he calling me?", "language": "en-IN", "force_sundowning": True}
    r1 = client.post("/api/smritiguard/ask", json=q)
    assert r1.status_code == 200, r1.text
    b1 = r1.json()
    assert b1["citation_label"] == "[Family Memory Profile]"
    assert b1["is_sundowning"] is True
    assert b1["rag_grounding"] and len(b1["rag_grounding"]["sources"]) >= 1

    r2 = client.post("/api/smritiguard/ask", json=q)
    assert r2.status_code == 200
    assert r2.json()["repetition_count"] >= 2

    alerts = client.get("/api/smritiguard/alerts")
    assert alerts.status_code == 200
    ab = alerts.json()
    assert ab["total_logs"] >= 2
    assert ab["sundowning_count"] >= 1
    assert ab["has_memory_care_flag"] is True
    assert ab["deescalation_guide"] is not None

    # Verify Golden Hour ICE Card displays the linked Safe-Return QR Memory Impairment banner
    ice = client.get("/api/emergency/ice/grandparent_savitri")
    assert ice.status_code == 200
    ib = ice.json()
    assert ib["memory_impairment_banner"] and "Safe-Return QR" in ib["memory_impairment_banner"]
    assert ib["safe_return_qr"]["memory_care_alert"] is True

    # Verify Post-Fall First-Aid Triage RAG returns cited steps
    triage = client.post(
        "/api/emergency/triage",
        json={"member_id": "grandparent_savitri", "incident_type": "elder_fall", "symptoms": "Fall with head bump"},
    )
    assert triage.status_code == 200
    tb = triage.json()
    assert tb["rag_grounding"] and len(tb["rag_grounding"]["sources"]) >= 1
