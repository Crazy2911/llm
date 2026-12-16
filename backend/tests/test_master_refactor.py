from __future__ import annotations

import base64
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pypdf import PdfReader

from agents.labpulse import extract_labs_deterministic, labpulse_agent
from app.agents.careops import careops_agent
from app.agents.maskvault import (
    OPAQUE_FILL_RGB,
    maskvault_agent,
    merge_pii_boxes,
    render_opaque_pii_boxes,
)
from app.agents.sarkarihaq import sarkari_haq_agent
from app.config import SAMPLE_DATA_DIR
from app.graph.seed import seed_initial_state
from app.main import app
from app.routers.rag import build_cited_dispute_letter
from rag.engine import rag_engine
from rag.ingestion import ingest_document_zero_pii
from rag.sanitizer import humanize_doc_title, humanize_slug, is_binary_or_garbage, sanitize_extracted_text
from services.gemini_service import gemini_service
from services.schemas import SpatialPIIBox, SpatialPIIResponse


@pytest.mark.asyncio
async def test_maskvault_indian_recognizers_and_clinical_preservation():
    sample = (
        "Patient: Ramesh Rao | Age: 72 | Sex: Male | BP: 138/84 mmHg\n"
        "Doctor: Dr. Manish V. Kulkarni | Reg: AMC-48291 | Ph: 020-25674829\n"
        "Address: Door 14-2-88, Kanuru, Vijayawada, PIN: 520007\n"
        "Aadhaar: 4829 7310 6542 | PAN: ABZPS7291K | Mobile: +91 98480 55123\n"
        "HbA1c 7.8% | Creatinine 1.05 mg/dL | Medication: Furosemide 40mg\n"
        "Line item: Cotton Pack | Non-Medical Consumables | Rs. 2850"
    )
    res = await maskvault_agent.redact(sample)
    redacted = res.redacted_text

    # PII must be masked
    assert "Ramesh Rao" not in redacted
    assert "Dr. Manish V. Kulkarni" not in redacted
    assert "AMC-48291" not in redacted
    assert "020-25674829" not in redacted
    assert "520007" not in redacted
    assert "4829 7310 6542" not in redacted
    assert "ABZPS7291K" not in redacted
    assert "98480 55123" not in redacted

    # Clinical readings, meds & billing lines must stay intact
    assert "Age: 72" in redacted
    assert "138/84 mmHg" in redacted
    assert "HbA1c 7.8%" in redacted
    assert "Creatinine 1.05 mg/dL" in redacted
    assert "Furosemide 40mg" in redacted
    assert "Cotton Pack" in redacted

    etypes = {e["entity_type"] for e in res.entities_masked}
    assert {"IN_PHONE", "IN_PIN", "MED_REG_ID", "IN_PAN", "IN_AADHAAR", "CONTEXT_NAME", "IN_ADDRESS"}.issubset(etypes)


def test_maskvault_box_merging_and_opaque_solid_fill():
    boxes = [
        {"box": [40, 50, 76, 74], "token": "[CONTEXT_NAME]"},
        {"box": [82, 51, 150, 74], "token": "[CONTEXT_NAME]"},
        {"box": [156, 50, 180, 74], "token": "[CONTEXT_NAME]"},
        {"box": [186, 50, 264, 74], "token": "[CONTEXT_NAME]"},
    ]
    merged = merge_pii_boxes(boxes, img_w=600, img_h=200)
    assert len(merged) == 1
    assert merged[0]["box"][0] == 40
    assert merged[0]["box"][2] == 264

    img = Image.new("RGB", (400, 200), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([45, 52, 260, 72], fill=(220, 38, 38))

    out_img, rendered = render_opaque_pii_boxes(img, merged)
    assert len(rendered) == 1
    # Corners/inside of the redacted region must be 100% opaque slate fill (15, 23, 42) — zero red bleed
    assert out_img.getpixel((42, 52)) == OPAQUE_FILL_RGB
    for px_x in range(45, 255, 10):
        rgb = out_img.getpixel((px_x, 62))
        assert not (rgb[0] > 180 and rgb[1] < 80 and rgb[2] < 80)


@pytest.mark.asyncio
async def test_maskvault_vision_assist_union_and_fallback(monkeypatch):
    img = Image.new("RGB", (500, 300), (255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    raw_img = buf.getvalue()

    async def _mock_boxes(image_bytes: bytes, mime_type: str = "image/png"):
        return SpatialPIIResponse(
            boxes=[
                SpatialPIIBox(label="SIGNATURE", box_2d=[700, 600, 850, 900]),
            ]
        )

    monkeypatch.setattr(gemini_service, "detect_spatial_pii_boxes", _mock_boxes)
    _before_b64, after_b64, rendered, engine = await maskvault_agent.redact_image_with_vision_assist(
        raw_img, known_text=""
    )
    assert len(rendered) >= 1
    assert "Vision Spatial Assist" in engine
    raw_out = base64.b64decode(after_b64.split(",", 1)[1])
    out_img = Image.open(io.BytesIO(raw_out)).convert("RGB")
    # Normalized (ymin=700..850, xmin=600..900) on 500x300 maps to x=300..450, y=210..255
    assert out_img.getpixel((302, 212)) == OPAQUE_FILL_RGB

    # Clean fallback to Stage 1 when Gemini Vision raises
    async def _fail_boxes(image_bytes: bytes, mime_type: str = "image/png"):
        raise RuntimeError("API unavailable")

    monkeypatch.setattr(gemini_service, "detect_spatial_pii_boxes", _fail_boxes)
    _fb_before, fb_after, _fb_rendered, fb_engine = await maskvault_agent.redact_image_with_vision_assist(
        raw_img, known_text=""
    )
    assert fb_after.startswith("data:image/png;base64,")
    assert "Vision Spatial Assist" not in fb_engine


@pytest.mark.asyncio
async def test_rag_binary_c2pa_gate_and_doc_scoped_retrieval():
    png_c2pa = "\x89PNG\r\n\x1a\nIHDR\x00\x00jumbf=/c2pa/c2pa.assertions/c2pa.hash.data"
    pdf_bin = "%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj"
    assert is_binary_or_garbage(png_c2pa) is True
    assert is_binary_or_garbage(pdf_bin) is True
    assert is_binary_or_garbage("Patient fasting blood sugar is 112 mg/dL after breakfast.") is False

    mixed = f"{png_c2pa}\nClean Discharge Advice: Take Telmisartan 40mg once daily.\n\x00\x01\x02"
    cleaned = sanitize_extracted_text(mixed)
    assert "c2pa" not in cleaned.lower()
    assert "Take Telmisartan 40mg once daily." in cleaned

    assert humanize_doc_title("9f8a7b6c-1234_lab_report.pdf") == "Lab Report"
    assert humanize_slug("rahul_call_time") == "Rahul's call time"

    rag_engine.bootstrap_public_corpora_sync()
    doc_txt = (
        "Diagnostic Summary for Family Care Policy #KUT-8821.\n"
        "Special Co-Pay Waiver Clause: Room rent up to Rs 7,500 per day is covered with zero waiting period."
    ).encode("utf-8")
    ing = await ingest_document_zero_pii(
        file_bytes=doc_txt,
        filename="a1b2c3d4_policy_schedule.txt",
        family_id="test_doc_scope_family",
        corpus_type="policy_vault",
    )
    doc_id = ing["doc_id"]
    assert ing["doc_name"] == "Policy Schedule"
    res = await rag_engine.query(
        "What is the room rent limit and waiting period?",
        family_id="test_doc_scope_family",
        doc_id=doc_id,
    )
    assert res.pipeline_trace.refused is False
    assert any(src.doc_name == "Policy Schedule" for src in res.sources)


def test_smart_dropzone_strict_routing_and_blank_rejection(monkeypatch):
    client = TestClient(app)
    client.post("/api/auth/demo")

    bill_pdf = (SAMPLE_DATA_DIR / "hospital_bill_sample.pdf").read_bytes()
    r_bill = client.post(
        "/api/smart-scan",
        files={"file": ("hospital_bill_sample.pdf", bill_pdf, "application/pdf")},
        data={"mode": "hospital_bill"},
    )
    assert r_bill.status_code == 200, r_bill.text
    assert r_bill.json()["routed_to"] == "hospital_bill"

    # Blank unclassifiable PNG must return 422 instead of defaulting to fridge_photo
    async def _no_cls(*args, **kwargs):
        return None

    monkeypatch.setattr(gemini_service, "classify_document_upload", _no_cls)
    blank = io.BytesIO()
    Image.new("RGB", (200, 200), (255, 255, 255)).save(blank, format="PNG")
    r_scan_auto = client.post(
        "/api/smart-scan",
        files={"file": ("scan_001.png", blank.getvalue(), "image/png")},
        data={"mode": "auto"},
    )
    assert r_scan_auto.status_code == 422

    r_smart_auto = client.post(
        "/api/smart/analyze",
        files={"file": ("scan_001.png", blank.getvalue(), "image/png")},
        data={"hint": "auto"},
    )
    assert r_smart_auto.status_code == 422


@pytest.mark.asyncio
async def test_labpulse_extraction_mismatch_and_brief_pdf(monkeypatch):
    sample_text = (
        "Patient Name: Savitri Devi\n"
        "Report Date: 2026-03-10\n"
        "HbA1c (Glycosylated Hemoglobin) : 7.8 % (4.0 - 5.6)\n"
        "Hemoglobin : 13.8 g/dL (12.0 - 16.0)\n"
        "Serum Creatinine : 1.05 mg/dL (0.7 - 1.3)\n"
        "Total Cholesterol : 218 mg/dL (< 200)\n"
        "HDL Cholesterol : 42 mg/dL (40 - 60)\n"
    )
    parsed = extract_labs_deterministic(sample_text, "9f8a7b6c_diagnostic_labs.txt")
    by_name = {row["test_name"]: row["value"] for row in parsed}
    assert by_name["HbA1c"] == pytest.approx(7.8)
    assert by_name["Hemoglobin"] == pytest.approx(13.8)
    assert by_name["Creatinine"] == pytest.approx(1.05)
    assert by_name["Total Cholesterol"] == pytest.approx(218.0)
    assert by_name["HDL Cholesterol"] == pytest.approx(42.0)

    async def _no_gem_lab(*args, **kwargs):
        return None

    monkeypatch.setattr(gemini_service, "extract_lab_report", _no_gem_lab)
    other_report = (
        "Patient Name: Vikram Desai\n"
        "Report Date: 2026-04-01\n"
        "Hemoglobin : 14.4 g/dL (13.0 - 17.0)\n"
        "Serum Creatinine : 0.92 mg/dL (0.7 - 1.3)\n"
    ).encode("utf-8")
    up_res = await labpulse_agent.upload_lab_report(
        file_bytes=other_report,
        filename="vikram_cbc.txt",
        family_id="demo_kanuru_family",
        member_id="savitri",
        member_name="Savitri Devi",
    )
    assert up_res["patient_mismatch_warning"]
    assert "Vikram Desai" in up_res["patient_mismatch_warning"]
    markers = up_res["current_upload"]["biomarkers"]
    assert len(markers) == 2
    assert all(r["test_name"] in ("Hemoglobin", "Creatinine") for r in markers)

    await seed_initial_state()
    client = TestClient(app)
    client.post("/api/auth/demo")
    r_pdf = client.get("/api/labs/doctor-brief/savitri")
    assert r_pdf.status_code == 200
    assert r_pdf.content.startswith(b"%PDF-")
    reader = PdfReader(io.BytesIO(r_pdf.content))
    pdf_txt = "\n".join(p.extract_text() or "" for p in reader.pages)
    assert "rahul_call_time" not in pdf_txt.lower()


@pytest.mark.asyncio
async def test_billaudit_irdai_non_payable_and_dispute_letter(monkeypatch):
    async def _no_gem_bill(*args, **kwargs):
        return None

    monkeypatch.setattr(gemini_service, "extract_hospital_bill", _no_gem_bill)
    bill_txt = (
        "Apollo Care Hospital Vijayawada\n"
        "Bill No: INV-2026-4419 | Date: 2026-02-18\n"
        "Patient: Savitri Devi\n"
        "Non-Medical Consumables (Gloves / Masks / Sanitizers) | 1 | 2850 | 2850\n"
        "Miscellaneous Admin and Admission Fee | 1 | 1500 | 1500\n"
        "Doctor Consultation | 2 | 800 | 1600\n"
        "Grand Total | 5950\n"
    ).encode("utf-8")

    audit = await sarkari_haq_agent.audit_hospital_bill(
        pdf_bytes=bill_txt,
        filename="apollo_hospital_bill.txt",
    )
    assert audit["potential_savings_inr"] >= 4350
    assert len(audit["flagged_items"]) >= 2
    assert all("description" in f and "issue_type" in f for f in audit["flagged_items"])

    letter = build_cited_dispute_letter(audit)
    assert "Apollo Care Hospital" in letter
    assert "INV-2026-4419" in letter
    assert "2026-02-18" in letter


@pytest.mark.asyncio
async def test_careops_no_mock_fallback_and_allergen_condition_guards(monkeypatch):
    async def _no_fridge(*args, **kwargs):
        return None

    monkeypatch.setattr(gemini_service, "extract_fridge_items", _no_fridge)
    blank = io.BytesIO()
    Image.new("RGB", (240, 180), (245, 245, 245)).save(blank, format="JPEG")
    fail_res = await careops_agent.generate_dual_meal_plan(
        fridge_image_bytes=blank.getvalue(),
        is_demo=False,
        family_members=[{"name": "Ananya", "role": "child", "age": 6, "allergens": ["Peanuts"], "conditions": []}],
    )
    assert fail_res["status"] == "extraction_failed"
    assert fail_res["detected_ingredients"] == []
    assert fail_res["error"]

    # Milk/Dairy child must NOT falsely block Peanut Butter, while Diabetes + Hypertension warn on juice/pickle
    plan = await careops_agent.generate_dual_meal_plan(
        ingredients=["Fresh Spinach", "Peanut Butter", "Mango Juice", "Mango Pickle", "Soy Sauce"],
        is_demo=False,
        family_members=[
            {
                "name": "Meera",
                "role": "elder",
                "age": 70,
                "allergens": [],
                "conditions": ["Type 2 Diabetes", "Hypertension"],
            },
            {
                "name": "Kabir",
                "role": "child",
                "age": 8,
                "allergens": ["Milk/Dairy"],
                "conditions": [],
            },
        ],
    )
    assert plan["status"] == "ok"
    assert "Peanut Butter" not in plan["blocked_allergens"]
    assert "Fresh Fresh" not in (plan.get("shared_base_meal") or "")
    cw_joined = " ".join(plan.get("condition_warnings") or []).lower()
    assert "mango juice" in cw_joined
    assert "mango pickle" in cw_joined or "soy sauce" in cw_joined
