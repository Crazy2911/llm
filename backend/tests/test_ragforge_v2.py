from __future__ import annotations

import json
import uuid
import pytest
from fastapi.testclient import TestClient

from app.config import SAMPLE_DATA_DIR
from app.graph.seed import seed_initial_state
from app.main import app
from rag.engine import rag_engine
from rag.ingestion import ingest_document_zero_pii


@pytest.mark.asyncio
async def test_a_hybrid_qdrant_bm25_flashrank_retrieval():
    await rag_engine.ensure_bootstrapped()
    res = await rag_engine.query(
        "What are the risks of taking Lasix 40mg and Frusenex 40mg together in a heatwave?",
        family_id="demo_kanuru_family",
    )
    assert res.pipeline_trace.refused is False
    assert res.pipeline_trace.chunks_searched >= 5
    assert len(res.sources) >= 1
    assert any("Furosemide" in s.doc_name or "Furosemide" in s.snippet for s in res.sources)
    assert res.sources[0].rerank_score >= 0.25
    assert any("Source" in s.text for s in res.answer_sentences)
    assert all(len(s.citation_ids) >= 1 for s in res.answer_sentences)


@pytest.mark.asyncio
async def test_b_mandatory_source_citations_across_all_agents():
    await seed_initial_state()
    client = TestClient(app)

    # 1. DischargeShield citations
    rx_pdf = (SAMPLE_DATA_DIR / "discharge_summary_savitri.pdf").read_bytes()
    r_rx = client.post(
        "/api/discharge/audit",
        files={"pdf": ("discharge_summary_savitri.pdf", rx_pdf, "application/pdf")},
    )
    assert r_rx.status_code == 200, r_rx.text
    rx_rag = r_rx.json().get("rag_grounding")
    assert rx_rag and not rx_rag["pipeline_trace"]["refused"]
    assert len(rx_rag["sources"]) >= 1
    assert any("[Source" in s["text"] for s in rx_rag["answer_sentences"])

    # 2. BillAudit citations + Cited Hospital Dispute Letter
    bill_pdf = (SAMPLE_DATA_DIR / "hospital_bill_sample.pdf").read_bytes()
    r_bill = client.post(
        "/api/sarkari/bill-audit",
        files={"bill": ("hospital_bill_sample.pdf", bill_pdf, "application/pdf")},
        data={"use_sample": "false"},
    )
    assert r_bill.status_code == 200, r_bill.text
    bill_data = r_bill.json()
    assert bill_data.get("dispute_letter") and "[Source 1]" in bill_data["dispute_letter"]
    assert len(bill_data["rag_grounding"]["sources"]) >= 1

    # 3. SarkariHaq scheme circular citations
    r_sch = client.get("/api/sarkari/schemes?age=72&state=Andhra%20Pradesh&role=elder")
    assert r_sch.status_code == 200, r_sch.text
    assert len(r_sch.json()["rag_grounding"]["sources"]) >= 1

    # 4. CareOps Kitchen ICMR-NIN citations
    r_meal = client.post("/api/kitchen/plan", json={"ingredients": ["paneer", "curd", "spinach", "moong dal"]})
    assert r_meal.status_code == 200, r_meal.text
    assert len(r_meal.json()["rag_grounding"]["sources"]) >= 1
    assert any("ICMR-NIN" in s["doc_name"] for s in r_meal.json()["rag_grounding"]["sources"])

    # 5. Cross-Lingual Telugu Elder Voice RAG -> English Source Proof
    r_xl = client.post(
        "/api/voice/rag-ask",
        json={"question": "ఆరోగ్యశ్రీ మరియు ఆయుష్మాన్ భారత్ పథకం వివరాలు చెప్పు", "language": "te-IN"},
    )
    assert r_xl.status_code == 200, r_xl.text
    assert len(r_xl.json()["rag_grounding"]["sources"]) >= 1

    # 6. Baseline vs RAG compare + 5-Domain RAGAS Eval endpoint
    r_cmp = client.post(
        "/api/rag/compare",
        json={"question": "Can hospitals charge Miscellaneous Admin and File Charges under IRDAI rules?"},
    )
    assert r_cmp.status_code == 200, r_cmp.text
    assert r_cmp.json()["ragas_scores"]["faithfulness"] >= 0.7

    r_eval = client.post("/api/rag/evaluate")
    assert r_eval.status_code == 200, r_eval.text
    assert r_eval.json()["aggregate"]["pass_rate"] >= 0.8


@pytest.mark.asyncio
async def test_c_hallucination_refusal_on_out_of_context_query():
    await rag_engine.ensure_bootstrapped()
    res = await rag_engine.query(
        "What is the exact quantum gravity telemetry formula for landing rockets on Europa in 2099?",
        family_id="demo_kanuru_family",
    )
    assert res.pipeline_trace.refused is True
    assert res.sources == []
    assert res.answer_sentences[0].grounding == "refused"
    assert "Not found in the indexed documents" in res.answer_text


@pytest.mark.asyncio
async def test_d_maskvault_pii_scrubbing_before_qdrant_indexing():
    raw_secret_doc = (
        "Patient Name: Savitri Devi Sharma\n"
        "Aadhaar Number: 4829 7310 6542\n"
        "PAN: ABZPS7291K\n"
        "Phone: +91 98480 55123\n"
        "Prescription: Tab. Telma 40mg once daily for Hypertension.\n"
    )
    ing = await ingest_document_zero_pii(
        raw_text=raw_secret_doc,
        filename="pii_test_rx.txt",
        family_id="tenant_pii_check",
        corpus_type="prescription",
    )
    assert ing["pii_scrubbed"] >= 3
    assert ing["chunks_indexed"] >= 1
    # Verify raw Aadhaar, PAN, and phone NEVER entered any indexed chunk!
    for ch in ing["chunks"]:
        txt = ch["text"]
        assert "4829 7310 6542" not in txt
        assert "ABZPS7291K" not in txt
        assert "98480 55123" not in txt
        assert "Telma 40mg" in txt


@pytest.mark.asyncio
async def test_e_telugu_tenglish_kavachscam_cites_mha_i4c_advisories():
    await seed_initial_state()
    client = TestClient(app)

    r = client.post(
        "/api/kavach/analyze",
        data={
            "transcript": "Police CBI digital arrest case ayyindi ventane dabbulu UPI PhonePe pampinchu OTP ivvu",
            "language": "te-IN",
            "use_sample": "false",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_scam_blocked"] is True
    assert body["triage"] == "RED"
    assert body["social_engineering_score"] >= 75.0
    rag_g = body.get("rag_grounding")
    assert rag_g and len(rag_g["sources"]) >= 1
    src_docs = " ".join(s["doc_name"] for s in rag_g["sources"])
    assert "MHA I4C" in src_docs or "RBI" in src_docs or "TRAI" in src_docs


@pytest.mark.asyncio
async def test_f_strict_non_demo_zero_leakage_across_rag_and_kg():
    await seed_initial_state()
    client = TestClient(app)

    signup = client.post(
        "/api/auth/signup",
        json={
            "parent_name": "Ananya Menon",
            "family_name": "Menon Family",
            "city": "Chennai",
            "state": "Tamil Nadu",
            "email": f"ananya.menon.{uuid.uuid4().hex[:6]}@example.com",
            "password": "SafePassword2026",
            "living_arrangement": "co_located",
            "members": [
                {
                    "id": "mem_menon_elder",
                    "role": "elder",
                    "name": "Radhakrishnan",
                    "age": 69,
                    "gender": "Male",
                    "city": "Chennai",
                    "state": "Tamil Nadu",
                    "allergens": ["Shellfish"],
                    "conditions": ["Hypertension"],
                }
            ],
            "caregivers": [],
        },
    )
    assert signup.status_code == 200, signup.text
    headers = {"Authorization": f"Bearer {signup.json()['token']}"}

    for ep in ["/api/rag/medical-graph", "/api/rag/dossier", "/api/family", "/api/alerts"]:
        resp = client.get(ep, headers=headers)
        assert resp.status_code == 200, (ep, resp.text)
        blob = json.dumps(resp.json()).lower()
        for forbidden in ["savitri", "aarav", "kanuru", "sharma", "lakshmi", "van #4"]:
            assert forbidden not in blob, f"LEAKAGE of '{forbidden}' in {ep}"

    # GraphRAG Assistant stays strictly isolated to Menon Family + public references
    r_ask = client.post(
        "/api/graph/ask",
        headers=headers,
        json={"question": "Summarize Radhakrishnan's saved allergen and hypertension condition"},
    )
    assert r_ask.status_code == 200, r_ask.text
    ans_low = r_ask.json()["answer"].lower()
    assert "savitri" not in ans_low and "aarav" not in ans_low
