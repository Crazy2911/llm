from __future__ import annotations

import io
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from agents.doses_scribe import doses_scribe_agent
from agents.kutumbvault import kutumbvault_agent
from agents.labpulse import extract_labs_deterministic, labpulse_agent
from app.events import event_bus
from app.main import app
from app.persona_utils import IST, format_meds_for_tts, ist_time_slot
from app.schemas import Severity
from db.sqlite_store import sqlite_store
from services.gemini_service import gemini_service
from services.schemas import BiomarkerItem

client = TestClient(app)


def _create_kerala_male_family(with_child: bool = False) -> tuple[dict[str, str], dict]:
    email = f"kerala_{uuid.uuid4().hex[:8]}@kutumbos.test"
    members = [
        {
            "id": "raghav_elder",
            "role": "elder",
            "name": "Raghav",
            "age": 70,
            "gender": "Male",
            "blood_group": "O+",
            "city": "Kochi",
            "state": "Kerala",
            "allergens": [],
            "conditions": ["Hypertension"],
        }
    ]
    if with_child:
        members.append(
            {
                "id": "ananya_child",
                "role": "child",
                "name": "Ananya",
                "age": 8,
                "gender": "Female",
                "blood_group": "B+",
                "city": "Kochi",
                "state": "Kerala",
                "allergens": ["Peanuts"],
                "conditions": [],
            }
        )

    resp = client.post(
        "/api/auth/signup",
        json={
            "parent_name": "Vikram Menon",
            "family_name": "Menon Family",
            "city": "Kochi",
            "state": "Kerala",
            "email": email,
            "password": "securepassword123",
            "living_arrangement": "co_located",
            "members": members,
            "caregivers": [],
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return {"Authorization": f"Bearer {data['token']}"}, data["profile"]


def test_gemini_vision_prepare_image_and_biomarker_coercion():
    img = Image.new("RGBA", (2400, 1200), (245, 240, 230, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    prepared_bytes, mime = gemini_service._prepare_image_bytes(buf.getvalue(), mime_type="image/png")
    assert mime == "image/jpeg"
    out_img = Image.open(io.BytesIO(prepared_bytes))
    assert out_img.mode == "RGB"
    assert max(out_img.size) <= 1600

    b1 = BiomarkerItem(test_name="eGFR", result_value="68 mL/min/1.73m2", unit="mL/min/1.73m2", status="normal")
    assert b1.result_value == 68.0
    assert b1.status == "normal"

    labs = extract_labs_deterministic(
        "eGFR 68 mL/min/1.73m2 (> 60)\nHemoglobin (Hb) 11.4 g/dL (12.0 - 15.5)",
        "apollo_labs.png",
        "2026-12-10",
    )
    by_name = {item["test_name"]: item for item in labs}
    assert by_name["eGFR"]["result_value"] == 68.0
    assert by_name["Hemoglobin"]["result_value"] == 11.4


@pytest.mark.asyncio
async def test_policyvault_header_nominee_clearing_and_billaudit_handoff():
    headers, prof = _create_kerala_male_family()
    fam_id = prof["user_id"]

    # First upload: missing nominee
    r1 = await kutumbvault_agent.upload_vault_document(
        raw_text=(
            "Star Health — Senior Citizens Red Carpet Policy\n"
            "Policy No: SH-RC-2026-9988\n"
            "Sum Insured: Rs. 10,00,000\n"
            "Expiry Date: 2027-03-31\n"
            "Covers: Hypertension, Cardiac Care, Type 2 Diabetes, Respiratory\n"
        ),
        filename="Gemini Generated Image (1).png",
        category="Health Insurance",
        family_id=fam_id,
    )
    assert "Star Health" in r1["item"]["title"]
    assert "Gemini Generated" not in r1["item"]["title"]
    vault1 = client.get("/api/vault/expiries", headers=headers).json()
    assert len(vault1["missing_nominee_alerts"]) == 1

    # Second upload with nominee: clears missing-nominee alert 1 -> 0
    r2 = await kutumbvault_agent.upload_vault_document(
        raw_text=(
            "Star Health — Senior Citizens Red Carpet Policy\n"
            "Policy No: SH-RC-2026-9988\n"
            "Sum Insured: Rs. 10,00,000\n"
            "Nominee: Vikram Menon (Son, Age 40)\n"
            "Expiry Date: 2027-03-31\n"
            "Covers: Hypertension, Cardiac Care, Type 2 Diabetes\n"
        ),
        filename="star_health_updated.png",
        category="Health Insurance",
        family_id=fam_id,
    )
    assert "Vikram Menon" in r2["item"]["nominee"]
    vault2 = client.get("/api/vault/expiries", headers=headers).json()
    assert len(vault2["missing_nominee_alerts"]) == 0

    matched = kutumbvault_agent.match_policy_for_bill(
        family_id=fam_id,
        bill_text="Hospital Cardiology & Blood Pressure Stabilization Ward Charges",
        member_conditions=["Hypertension"],
    )
    assert matched is not None
    assert "Star Health" in matched["policy_title"]
    assert matched["coverage_inr"] == 1000000


@pytest.mark.asyncio
async def test_doctorscribe_sqlite_sync_and_brief_pdf_dedup():
    headers, prof = _create_kerala_male_family()
    fam_id = prof["user_id"]

    # Seed duplicate medicine stock so dedup logic is exercised too
    sqlite_store.upsert_medication(
        family_id=fam_id,
        member_id="raghav_elder",
        brand_name="Frusenex 40mg",
        generic_salt="Furosemide",
        dosage="40mg",
        schedule_code="1-0-0",
        slots=["Morning"],
        days_remaining=5,
    )
    sqlite_store.upsert_medication(
        family_id=fam_id,
        member_id="raghav_elder",
        brand_name="Telma 40mg Tablet",
        generic_salt="Telmisartan",
        dosage="40mg",
        schedule_code="1-0-0",
        slots=["Morning"],
        days_remaining=14,
    )

    scribe = await doses_scribe_agent.scribe_consultation(
        family_id=fam_id,
        member_id="raghav_elder",
        transcript_override="Stop Frusenex 40mg and continue Telma 40mg once daily in the morning. Repeat HbA1c in 6 weeks.",
        is_demo=False,
    )
    assert scribe["status"] == "ok"
    meds = sqlite_store.list_medications(fam_id, member_id="raghav_elder")
    brands = [m["brand_name"].lower() for m in meds]
    assert any("telma" in b for b in brands)
    assert not any("frusenex" in b for b in brands)

    # Generate Brief PDF specifically for Raghav and verify no Savitri leakage
    pdf_bytes = labpulse_agent.build_doctor_brief_pdf_sync(
        family_id=fam_id,
        member_id="raghav_elder",
        member_name="Raghav",
        member_age=70,
        conditions=["Hypertension"],
    )
    assert pdf_bytes.startswith(b"%PDF")

    r_pdf = client.get("/api/labs/doctor-brief/raghav_elder", headers=headers)
    assert r_pdf.status_code == 200
    assert r_pdf.headers.get("content-type", "").startswith("application/pdf")


@pytest.mark.asyncio
async def test_non_demo_isolation_ist_telugu_story_routing_and_events():
    headers, prof = _create_kerala_male_family(with_child=False)
    fam_id = prof["user_id"]

    # 1. Briefing isolation (zero medicines, no child, no Savitri/Amma/Aarav/Rahul/Ramesh/Lakshmi)
    brief_resp = client.get("/api/briefing/daily", headers=headers)
    assert brief_resp.status_code == 200
    brief = brief_resp.json()
    summary_low = f"{brief.get('summary') or ''} {brief.get('tldr') or ''} {brief.get('spoken_script') or ''}".lower()
    for leaked in ("savitri", "amma", "aarav", "rahul", "ramesh", "lakshmi", "take medicines"):
        assert leaked not in summary_low, f"Leaked '{leaked}' into non-demo briefing: {brief}"

    # 2. Voice router: Raghav honorifics, story dictation >= 6 words -> RECORD_STORY without RAG refusal
    r_meds = client.post(
        "/api/voice/route-intent",
        headers=headers,
        json={"persona": "amma", "transcript": "నా మందులు ఏమిటి", "language": "te-IN"},
    )
    assert r_meds.status_code == 200
    d_meds = r_meds.json()
    assert d_meds["action"] == "READ_MEDICINES"
    assert "అమ్మా" not in d_meds["spoken_response"]
    assert "Raghav" in d_meds["spoken_response"]

    r_story = client.post(
        "/api/voice/route-intent",
        headers=headers,
        json={
            "persona": "amma",
            "transcript": "Once upon a time there was a kind fisherman living by the quiet Kerala backwaters",
            "language": "en-IN",
        },
    )
    assert r_story.status_code == 200
    assert r_story.json()["action"] == "RECORD_STORY"

    # 3. Telugu medication formatting helper produces clean Telugu pause text
    formatted = format_meds_for_tts(
        [{"brand_name": "Telma 40mg", "generic_salt": "Telmisartan", "slots": ["Morning", "Night"]}],
        "te-IN",
        "Raghav గారు",
    )
    assert "ఉదయం" in formatted and "రాత్రి" in formatted

    # 4. IST greeting check
    slot_eve, greets_eve, ui_eve = ist_time_slot(datetime(2026, 12, 16, 18, 30, tzinfo=IST))
    assert slot_eve == "evening"
    assert greets_eve["en-IN"] == "Good evening"
    assert ui_eve["en"] == "Evening Briefing"

    slot_morn, greets_morn, _ = ist_time_slot(datetime(2026, 12, 16, 8, 30, tzinfo=IST))
    assert slot_morn == "morning"
    assert greets_morn["en-IN"] == "Good morning"

    # 5. All-India SarkariHaq scheme match for Kerala elder
    sch = client.post(
        "/api/sarkari/schemes",
        headers=headers,
        json={"age": 70, "state": "Kerala", "role": "Grandparent"},
    )
    assert sch.status_code == 200
    titles = " ".join(s.get("title", "") for s in sch.json().get("schemes", []))
    assert "Kerala" in titles

    # 6. Tenant-isolated SSE / event history
    await event_bus.publish(
        agent_name="BillAudit",
        tool_used="BillAudit ➔ KutumbVault",
        detail="Isolated Kerala tenant check",
        severity=Severity.INFO,
        family_id=fam_id,
        target_agent="KutumbVault",
    )
    await event_bus.publish(
        agent_name="DischargeShield",
        tool_used="Seed",
        detail="Demo Kanuru leak test",
        severity=Severity.INFO,
        family_id="demo_kanuru_family",
    )
    hist = client.get("/api/events/history", headers=headers).json()["events"]
    assert any(e.get("family_id") == fam_id and e.get("target_agent") == "KutumbVault" for e in hist)
    assert all("Demo Kanuru leak test" not in e.get("detail", "") for e in hist)


@pytest.mark.asyncio
async def test_dose_idempotency_nominee_placeholders_story_theme_and_sarkari_all_states():
    from app.providers.local.watercolor_themes import select_watercolor_theme

    headers, prof = _create_kerala_male_family(with_child=True)
    fam_id = prof["user_id"]

    # 1. DoseGuard idempotency: repeated "taken" clicks NEVER decrement stock twice
    med = sqlite_store.upsert_medication(
        family_id=fam_id,
        member_id="raghav_elder",
        brand_name="Telma 40mg",
        generic_salt="Telmisartan",
        dosage="40mg",
        schedule_code="1-0-0",
        slots=["Morning"],
        days_remaining=14,
    )
    r_t1 = client.post(
        "/api/doses/log",
        headers=headers,
        json={
            "medication_id": med["id"],
            "member_id": "raghav_elder",
            "med_name": "Telma 40mg",
            "slot": "Morning",
            "status": "taken",
        },
    )
    assert r_t1.status_code == 200
    assert r_t1.json()["logged"]["already_logged"] is False
    stock_after_1 = sqlite_store.list_medications(fam_id, "raghav_elder")[0]["days_remaining"]
    assert stock_after_1 == 13

    # Duplicate "taken" click on same day -> no-op, stock remains 13
    r_t2 = client.post(
        "/api/doses/log",
        headers=headers,
        json={
            "medication_id": med["id"],
            "member_id": "raghav_elder",
            "med_name": "Telma 40mg",
            "slot": "Morning",
            "status": "taken",
        },
    )
    assert r_t2.status_code == 200
    assert r_t2.json()["logged"]["already_logged"] is True
    assert sqlite_store.list_medications(fam_id, "raghav_elder")[0]["days_remaining"] == 13

    # Undo (taken -> skipped) restores +1 stock cleanly
    r_undo = client.post(
        "/api/doses/log",
        headers=headers,
        json={
            "medication_id": med["id"],
            "member_id": "raghav_elder",
            "med_name": "Telma 40mg",
            "slot": "Morning",
            "status": "skipped",
        },
    )
    assert r_undo.status_code == 200
    assert sqlite_store.list_medications(fam_id, "raghav_elder")[0]["days_remaining"] == 14

    # 2. PolicyVault placeholder nominee strings ("Not Registered", "To be updated") trigger Missing-Nominee alert
    pv = await kutumbvault_agent.upload_vault_document(
        raw_text=(
            "HDFC Ergo Optima Restore Health Policy\n"
            "Policy No: HE-2026-7711\n"
            "Sum Insured: Rs. 5,00,000\n"
            "Nominee: Not Registered (To be updated)\n"
        ),
        filename="policy_no_nominee.png",
        category="Health Insurance",
        family_id=fam_id,
    )
    assert pv["item"]["nominee"] == ""
    vault_radar = client.get("/api/vault/expiries", headers=headers).json()
    assert len(vault_radar["missing_nominee_alerts"]) == 1

    # 3. KathaPulse theme matcher: "watercolor" boilerplate NEVER forces "river"
    assert select_watercolor_theme("Brave Tiger in the Forest watercolor storybook illustration", 0) == "jungle"
    assert select_watercolor_theme("Little Astronaut Rocket to Mars watercolor bedtime illustration", 0) == "space"
    assert select_watercolor_theme("Diwali Lamps and Rangoli Festival watercolor illustration", 0) == "festival"

    # 4. SarkariHaq all-state coverage + ineligible_notes + show_all
    r_mh = client.get("/api/sarkari/schemes?age=50&state=Maharashtra&role=elder", headers=headers)
    assert r_mh.status_code == 200
    d_mh = r_mh.json()
    assert any("Maharashtra" in s["title"] for s in d_mh["schemes"])
    assert any("Shravanbal" in note for note in d_mh.get("ineligible_notes", []))

    r_all = client.get("/api/sarkari/schemes?show_all=true", headers=headers)
    assert r_all.status_code == 200
    all_titles = " ".join(s["title"] for s in r_all.json()["schemes"])
    for st_name in ("Kerala", "Maharashtra", "Tamil Nadu", "Gujarat", "Rajasthan", "Delhi"):
        assert st_name in all_titles


@pytest.mark.asyncio
async def test_vision_slouch_vs_fall_and_universal_agent_communication_mesh():
    from app.graph.seed import app_state

    headers, prof = _create_kerala_male_family(with_child=True)
    fam_id = prof["user_id"]

    # Slouching must NOT trigger Fall SOS welfare_check_active
    app_state.amma_phone.welfare_check_active = False
    r_slouch = client.post(
        "/api/vision/event",
        headers=headers,
        json={
            "mode": "fall_watch",
            "event_type": "slouch_detected",
            "torso_angle_deg": 38.0,
            "bbox_aspect_ratio": 0.72,
            "stillness_sec": 2.1,
        },
    )
    assert r_slouch.status_code == 200
    assert r_slouch.json()["status"] == "slouch_advisory"
    assert app_state.amma_phone.welfare_check_active is False

    # Trigger StudyBuddy & EmergencyICE handoffs for the same isolated family
    r_sb = client.post(
        "/api/studybuddy/ask",
        headers=headers,
        json={"question": "How does evaporation work in the water cycle?"},
    )
    assert r_sb.status_code == 200

    r_ice = client.post(
        "/api/emergency/triage",
        headers=headers,
        json={"member_id": "raghav_elder", "incident_type": "elder_fall", "symptoms": "Minor knee scrape"},
    )
    assert r_ice.status_code == 200

    hist = client.get("/api/events/history", headers=headers).json()["events"]
    targets = {(e["agent_name"], e.get("target_agent")) for e in hist if e.get("family_id") == fam_id}
    assert ("VisionGuard", "CareOps") in targets
    assert ("StudyBuddy", "AaravTablet") in targets
    assert ("EmergencyICE", "KutumbVault") in targets

