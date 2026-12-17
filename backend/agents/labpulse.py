from __future__ import annotations

import asyncio
import io
import re
from datetime import datetime, timezone
from typing import Any, Optional

from db.sqlite_store import sqlite_store
from rag.engine import rag_engine
from rag.ingestion import ingest_document_zero_pii
from rag.sanitizer import humanize_doc_title, humanize_slug
from services.gemini_service import gemini_service

_BIOMARKER_SPECS: list[tuple[str, str, re.Pattern[str], Optional[re.Pattern[str]], float, float]] = [
    ("HbA1c", "%", re.compile(r"\b(?:hba1c|glycosylated\s+h[ae]moglobin|glycated\s+h[ae]moglobin)\b", re.I), None, 4.0, 6.4),
    ("Fasting Glucose", "mg/dL", re.compile(r"\bfasting\s*(?:blood\s*)?(?:glucose|sugar)\b", re.I), None, 70.0, 99.0),
    ("eGFR", "mL/min/1.73m2", re.compile(r"\begfr\b", re.I), None, 60.0, 140.0),
    ("Creatinine", "mg/dL", re.compile(r"\b(?:serum\s*)?creatinine\b", re.I), None, 0.6, 1.3),
    ("Total Cholesterol", "mg/dL", re.compile(r"\btotal\s*cholesterol\b", re.I), None, 0.0, 200.0),
    ("HDL Cholesterol", "mg/dL", re.compile(r"\bhdl(?:\s*cholesterol)?\b", re.I), None, 40.0, 100.0),
    ("LDL Cholesterol", "mg/dL", re.compile(r"\bldl(?:\s*cholesterol)?\b", re.I), None, 0.0, 100.0),
    ("Triglycerides", "mg/dL", re.compile(r"\btriglycerides?\b", re.I), None, 0.0, 150.0),
    ("TSH", "mIU/L", re.compile(r"\btsh\b", re.I), None, 0.4, 4.5),
    ("Vitamin D", "ng/mL", re.compile(r"\bvitamin\s*d(?:\s*25)?\b", re.I), None, 30.0, 100.0),
    ("Vitamin B12", "pg/mL", re.compile(r"\bvitamin\s*b12\b", re.I), None, 250.0, 900.0),
    (
        "Hemoglobin",
        "g/dL",
        re.compile(r"\bhemoglobin\s*\(\s*hb\s*\)|\b(?:hemoglobin|haemoglobin|hb)\b", re.I),
        re.compile(r"\b(?:hba1c|glycosylated|glycated)\b", re.I),
        12.0,
        16.5,
    ),
]

_REF_RANGE_STRIP_RE = re.compile(
    r"\(\s*[<>≤≥]?\s*\d+(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)?\s*\)|"
    r"\b\d+(?:\.\d+)?\s*[-–]\s*\d+(?:\.\d+)?\b|"
    r"[<>≤≥]\s*\d+(?:\.\d+)?"
)

_UNIT_STRIP_RE = re.compile(
    r"\bmL/min/1\.73\s*m2\b|\b1\.73\s*m2\b|\bmg/dL\b|\bg/dL\b|\bng/mL\b|\bpg/mL\b|\bmIU/L\b|\buIU/mL\b|\bmmol/L\b|\bIU/L\b",
    re.I,
)


def _classify_status(val: float, low: float, high: float) -> str:
    if val < low:
        return "low"
    if val > high:
        return "high"
    return "normal"


def _canonical_biomarker_name(raw_name: str) -> str:
    low = (raw_name or "").strip().lower()
    if any(k in low for k in ("hba1c", "glycosylated", "glycated")):
        return "HbA1c"
    if "hdl" in low:
        return "HDL Cholesterol"
    if "ldl" in low:
        return "LDL Cholesterol"
    if "total" in low and "chol" in low:
        return "Total Cholesterol"
    if "triglyceride" in low:
        return "Triglycerides"
    if "creatinine" in low:
        return "Creatinine"
    if "egfr" in low:
        return "eGFR"
    if "fasting" in low or "fbs" in low:
        return "Fasting Glucose"
    if "vitamin b12" in low or "b12" in low:
        return "Vitamin B12"
    if "vitamin d" in low:
        return "Vitamin D"
    if "tsh" in low:
        return "TSH"
    if "hemoglobin" in low or "haemoglobin" in low or low == "hb":
        return "Hemoglobin"
    return (raw_name or "").strip()


def extract_labs_deterministic(text: str, doc_name: str, report_date: str = "") -> list[dict[str, Any]]:
    """
    Line-aware deterministic lab parser:
      - Strips reference ranges (e.g. '0.7 - 1.3', '< 200') before picking result_value
      - Explicitly excludes HbA1c / Glycosylated Hemoglobin when matching Hemoglobin
    """
    clean_title = humanize_doc_title(doc_name)
    if not report_date:
        date_m = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
        report_date = date_m.group(1) if date_m else datetime.now(timezone.utc).strftime("%Y-%m-%d")

    found: list[dict[str, Any]] = []
    seen_tests: set[str] = set()

    for line in text.splitlines():
        sline = line.strip()
        if not sline:
            continue
        for name, unit, inc_pat, exc_pat, low, high in _BIOMARKER_SPECS:
            if name in seen_tests:
                continue
            m_name = inc_pat.search(sline)
            if not m_name:
                continue
            if exc_pat and exc_pat.search(sline):
                continue

            # Search only AFTER the biomarker label, and strip reference range intervals first
            tail = sline[m_name.end() :]
            # Capture explicit reference range string if present for transparency
            m_ref = re.search(r"(\d+(?:\.\d+)?\s*[-–]\s*\d+(?:\.\d+)?|[<>]\s*\d+(?:\.\d+)?)", tail)
            ref_range = m_ref.group(1).strip() if m_ref else f"{low}-{high}"

            tail_no_ref = _REF_RANGE_STRIP_RE.sub(" ", tail)
            tail_no_ref = _UNIT_STRIP_RE.sub(" ", tail_no_ref)
            m_val = re.search(r"[:\s|=-]*(\d+(?:\.\d+)?)", tail_no_ref)
            if not m_val:
                continue
            val = float(m_val.group(1))
            found.append(
                {
                    "test_name": name,
                    "value": val,
                    "result_value": val,
                    "unit": unit,
                    "reference_range": ref_range,
                    "test_date": report_date,
                    "status": _classify_status(val, low, high),
                    "doc_name": clean_title,
                }
            )
            seen_tests.add(name)
            break

    return found


def _extract_patient_name_from_text(text: str) -> str:
    m = re.search(r"\bPatient(?:\s*Name)?\s*:\s*([A-Za-z][A-Za-z.\s]{1,50})", text, re.I)
    if not m:
        return ""
    candidate = m.group(1).splitlines()[0]
    candidate = re.split(r"\b(?:Age|Gender|Sex|Date|ID|MRN|UHID)\b", candidate, flags=re.I)[0]
    return candidate.strip(" ,:-|")


def _names_match(extracted_name: str, active_name: str) -> bool:
    if not extracted_name or not active_name:
        return True
    # Scrubbed token like [PERSON_1] or [CONTEXT_NAME_1] cannot be asserted as a mismatch
    if re.search(r"\[[A-Z_]+_\d+\]", extracted_name):
        return True
    e_toks = {t for t in re.findall(r"[a-z]{2,}", extracted_name.lower()) if t not in ("mr", "mrs", "ms", "dr", "smt", "shri")}
    a_toks = {t for t in re.findall(r"[a-z]{2,}", active_name.lower()) if t not in ("mr", "mrs", "ms", "dr", "smt", "shri")}
    if not e_toks or not a_toks:
        return True
    return bool(e_toks & a_toks)


class LabPulseAgent:
    """Module 4: Longitudinal Lab-Trend & Biomarker Interpreter + 1-Page Pre-Doctor Visit Brief PDF."""

    async def upload_lab_report(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        family_id: str,
        member_id: str,
        member_name: str = "",
    ) -> dict[str, Any]:
        clean_title = humanize_doc_title(filename)
        ingested = await ingest_document_zero_pii(
            file_bytes=file_bytes,
            filename=filename,
            family_id=family_id,
            member_id=member_id,
            corpus_type="lab_report",
        )

        is_img = filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) or file_bytes.startswith((b"\x89PNG", b"\xff\xd8\xff"))
        mime = "image/png" if (filename.lower().endswith(".png") or file_bytes.startswith(b"\x89PNG")) else ("image/jpeg" if is_img else "application/pdf")

        # Strict Pydantic biomarker extraction (gemini-2.5-flash)
        gem = await gemini_service.extract_lab_report(
            file_bytes=file_bytes,
            mime_type=mime,
            text_hint=ingested["redacted_text_preview"],
        )

        extracted_rows: list[dict[str, Any]] = []
        extracted_patient = ""
        report_date = ""

        if gem is not None and gem.biomarkers:
            extracted_patient = (gem.patient_name or "").strip()
            report_date = (gem.report_date or "").strip()[:10]
            date_to_use = report_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
            for b in gem.biomarkers:
                canon = _canonical_biomarker_name(b.test_name)
                extracted_rows.append(
                    {
                        "test_name": canon,
                        "value": float(b.result_value),
                        "result_value": float(b.result_value),
                        "unit": b.unit.strip(),
                        "reference_range": b.reference_range.strip(),
                        "test_date": date_to_use,
                        "status": b.status.lower(),
                        "doc_name": clean_title,
                    }
                )
        else:
            # Deterministic line-aware fallback on full OCR/text (scrubbed in memory before parsing)
            from app.agents.maskvault import maskvault_agent
            from app.providers.factory import providers

            unmasked_text = await providers.ocr.extract_text(file_bytes, filename)
            raw_ocr = (
                maskvault_agent.redact_text_sync(unmasked_text).redacted_text
                if unmasked_text.strip()
                else ingested["redacted_text_preview"]
            )
            if not extracted_patient:
                extracted_patient = _extract_patient_name_from_text(unmasked_text) or _extract_patient_name_from_text(raw_ocr)
            if raw_ocr.strip():
                extracted_rows = extract_labs_deterministic(raw_ocr, filename, report_date=report_date)
                if extracted_rows:
                    report_date = extracted_rows[0]["test_date"]

        if not extracted_rows:
            dbg = getattr(gemini_service, "last_error", "") or ""
            return {
                "doc_name": clean_title,
                "pii_scrubbed": ingested["pii_scrubbed"],
                "extracted_rows": [],
                "current_upload": {
                    "doc_name": clean_title,
                    "patient_name": extracted_patient,
                    "report_date": report_date,
                    "biomarkers": [],
                },
                "patient_mismatch_warning": None,
                "error": f"Could not extract structured biomarkers from {filename}. Ensure a clear lab report PDF/image."
                + (f" [{dbg}]" if dbg else ""),
                "debug_reason": dbg,
                "before_image_b64": ingested.get("before_image_b64"),
                "after_image_b64": ingested.get("after_image_b64"),
                "trends": await self.get_trends(family_id=family_id, member_id=member_id),
            }

        # Detect patient mismatch cleanly & never blend mismatched patient labs into active member's baseline
        mismatch_warn: Optional[str] = None
        if member_name and extracted_patient and not _names_match(extracted_patient, member_name):
            mismatch_warn = (
                f"Patient mismatch: Uploaded report lists '{extracted_patient}', which differs from active member '{member_name}'. "
                "Displayed below as an isolated upload without overwriting historical baselines."
            )

        sqlite_store.record_document(
            family_id=family_id,
            member_id=member_id,
            doc_name=clean_title,
            corpus_type="lab_report",
            pii_scrubbed=ingested["pii_scrubbed"],
            chunks_count=ingested["chunks_indexed"],
            effective_date=report_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        )

        saved = (
            sqlite_store.add_lab_results(family_id, member_id, extracted_rows)
            if not mismatch_warn
            else extracted_rows
        )
        trends = await self.get_trends(family_id=family_id, member_id=member_id)

        abnormal = [r for r in extracted_rows if str(r.get("status", "")).lower() in ("high", "low", "borderline")]
        from app.events import event_bus
        from app.schemas import Severity

        await event_bus.publish(
            agent_name="LabPulse",
            tool_used="MaskVault ➔ LabPulse ➔ CareOps & PreDoctorBrief",
            detail=(
                f"Parsed {len(extracted_rows)} biomarker(s) from '{clean_title}' "
                f"({len(abnormal)} abnormal flag(s)) -> Synced to CareOps Diet & Pre-Doctor Visit Brief."
            ),
            severity=Severity.AMBER if abnormal else Severity.GREEN,
            family_id=family_id,
            target_agent="CareOps",
            model_tier="vision:labpulse",
        )

        return {
            "doc_name": clean_title,
            "pii_scrubbed": ingested["pii_scrubbed"],
            "extracted_rows": saved,
            "current_upload": {
                "doc_name": clean_title,
                "patient_name": extracted_patient,
                "report_date": report_date or (extracted_rows[0]["test_date"] if extracted_rows else ""),
                "biomarkers": extracted_rows,
            },
            "patient_mismatch_warning": mismatch_warn,
            "before_image_b64": ingested.get("before_image_b64"),
            "after_image_b64": ingested.get("after_image_b64"),
            "trends": trends,
        }

    async def get_trends(self, *, family_id: str, member_id: str) -> dict[str, Any]:
        rows = sqlite_store.list_lab_results(family_id, member_id)
        by_test: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            by_test.setdefault(r["test_name"], []).append(r)

        series: list[dict[str, Any]] = []
        abnormal_summary: list[str] = []
        for test_name, pts in by_test.items():
            pts_sorted = sorted(pts, key=lambda x: x["test_date"])
            latest = pts_sorted[-1]
            first = pts_sorted[0]
            delta = round(float(latest["value"]) - float(first["value"]), 2) if len(pts_sorted) > 1 else 0.0
            direction = "rising" if delta > 0.05 else ("falling" if delta < -0.05 else "stable")
            if latest["status"] in ("high", "low", "borderline") or abs(delta) >= 0.4:
                abnormal_summary.append(
                    f"{test_name}: {latest['value']} {latest['unit']} ({latest['status']}, {direction} {delta:+.2f} since {first['test_date']})"
                )
            series.append(
                {
                    "test_name": test_name,
                    "unit": latest["unit"],
                    "latest_value": latest["value"],
                    "latest_date": latest["test_date"],
                    "status": latest["status"],
                    "delta": delta,
                    "direction": direction,
                    "points": [
                        {
                            "date": p["test_date"],
                            "value": p["value"],
                            "status": p["status"],
                            "doc_name": humanize_doc_title(str(p.get("doc_name", ""))),
                        }
                        for p in pts_sorted
                    ],
                }
            )

        rag_g = None
        if series:
            q = (
                "Interpret clinical biomarker trends using ICMR reference ranges: "
                + "; ".join(abnormal_summary[:4] or [f"{s['test_name']} {s['latest_value']} {s['unit']}" for s in series[:4]])
            )
            rag_res = await rag_engine.query(
                q,
                family_id=family_id,
                member_id=member_id if member_id != "all" else None,
                corpus_types=["lab_references", "lab_report"],
                namespaces=["icmr_guidelines", "uploaded_docs"],
            )
            rag_g = rag_res.model_dump()

        return {
            "family_id": family_id,
            "member_id": member_id,
            "total_readings": len(rows),
            "series": series,
            "abnormal_alerts": abnormal_summary,
            "rag_grounding": rag_g,
        }

    def build_doctor_brief_pdf_sync(
        self,
        *,
        family_id: str,
        member_id: str,
        member_name: str,
        member_age: int,
        conditions: list[str],
    ) -> bytes:
        """
        Generate a clean 1-Page Pre-Doctor Visit Brief PDF:
          - Deduplicates biomarker rows by (date, biomarker, value, source)
          - Uses readable document titles (never raw UUIDs)
          - Humanizes all SmritiGuard internal slugs (e.g. 'rahul_call_time' -> 'Rahul's call time')
        """
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        raw_labs = sqlite_store.list_lab_results(family_id, member_id)
        raw_meds = sqlite_store.list_medications(family_id, member_id if member_id != "all" else None)
        # Deduplicate Section 2 by normalized (brand_root, generic_salt, dosage), keeping the most recent record
        meds_by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
        for m in sorted(raw_meds, key=lambda x: str(x.get("updated_at") or "")):
            brand_tok = re.sub(r"[^a-z0-9]+", "", str(m.get("brand_name") or "").lower().split()[0]) if str(m.get("brand_name") or "").strip() else ""
            salt_tok = str(m.get("generic_salt") or "").strip().lower()
            dose_tok = re.sub(r"\s+", "", str(m.get("dosage") or "").strip().lower())
            if not dose_tok:
                dm = re.search(r"\b(\d+(?:\.\d+)?\s?(?:mg|mcg|g))\b", str(m.get("brand_name") or ""), re.I)
                dose_tok = re.sub(r"\s+", "", dm.group(1).lower()) if dm else ""
            meds_by_key[(brand_tok, salt_tok, dose_tok)] = m
        meds = list(meds_by_key.values())
        cog_logs = sqlite_store.list_cognitive_logs(family_id, member_id if member_id != "all" else None)

        # Deduplicate biomarker rows by (date, test_name, rounded_value, readable_source)
        dedup_labs: list[dict[str, Any]] = []
        seen_lab_keys: set[tuple[str, str, float, str]] = set()
        for r in raw_labs:
            src_title = humanize_doc_title(str(r.get("doc_name", "")))
            key = (
                str(r.get("test_date", "")),
                str(r.get("test_name", "")).strip().lower(),
                round(float(r.get("value", 0.0)), 3),
                src_title.lower(),
            )
            if key not in seen_lab_keys:
                seen_lab_keys.add(key)
                dedup_labs.append({**r, "doc_name": src_title})

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=34, bottomMargin=34)
        styles = getSampleStyleSheet()
        story = [
            Paragraph("<b>KutumbOS — 1-Page Pre-Doctor Visit Brief</b>", styles["Title"]),
            Paragraph(
                f"Patient: <b>{member_name}</b> (Age {member_age}) · Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} · "
                "<i>Non-Diagnostic Caregiver Summary — For Qualified Physician Review</i>",
                styles["Normal"],
            ),
            Spacer(1, 10),
            Paragraph(f"<b>Active Conditions:</b> {', '.join(conditions) or 'None recorded'}", styles["Normal"]),
            Spacer(1, 8),
            Paragraph("<b>1. Longitudinal Lab Biomarker Trends (LabPulse RAG)</b>", styles["Heading3"]),
        ]

        if dedup_labs:
            tbl_data = [["Date", "Biomarker", "Value", "Status", "Source"]]
            for r in dedup_labs[-12:]:
                tbl_data.append(
                    [
                        r["test_date"],
                        r["test_name"],
                        f"{r['value']} {r['unit']}",
                        str(r["status"]).upper(),
                        str(r["doc_name"])[:30],
                    ]
                )
            t = Table(tbl_data, colWidths=[72, 115, 95, 70, 165])
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
                    ]
                )
            )
            story.append(t)
        else:
            story.append(Paragraph("No lab reports uploaded yet for this member.", styles["Normal"]))

        story.append(Spacer(1, 8))
        story.append(Paragraph("<b>2. Active Medications & Refill Status</b>", styles["Heading3"]))
        if meds:
            for m in meds[:8]:
                story.append(
                    Paragraph(
                        f"• <b>{m['brand_name']}</b> ({m['generic_salt']}) — Schedule: {m['schedule_code']} ({', '.join(m['slots'])}) · {m['days_remaining']} days stock left",
                        styles["Normal"],
                    )
                )
        else:
            story.append(Paragraph("No active prescriptions synced yet.", styles["Normal"]))

        story.append(Spacer(1, 8))
        story.append(Paragraph("<b>3. SmritiGuard Cognitive & Memory Care Trends</b>", styles["Heading3"]))
        if cog_logs:
            sundowning_cnt = sum(1 for c in cog_logs if c.get("is_sundowning"))
            topics: dict[str, int] = {}
            for c in cog_logs:
                tk = humanize_slug(str(c.get("topic_key") or "memory_anchor"))
                topics[tk] = topics.get(tk, 0) + 1
            repeated = [f"{k} ({v}x)" for k, v in topics.items() if v >= 2]
            story.append(
                Paragraph(
                    f"Logged {len(cog_logs)} memory-anchor interaction(s); evening sundowning events: {sundowning_cnt}; "
                    f"repeated-question clusters: {', '.join(repeated) or 'None'}.",
                    styles["Normal"],
                )
            )
            for c in cog_logs[:3]:
                tk_raw = str(c.get("topic_key") or "")
                detail_clean = str(c.get("detail") or "")
                if tk_raw:
                    detail_clean = detail_clean.replace(tk_raw, humanize_slug(tk_raw))
                story.append(
                    Paragraph(
                        f"• [{c['created_at'][:10]}] \"{c['question_text'][:100]}\" — {detail_clean[:110]}",
                        styles["Normal"],
                    )
                )
        else:
            story.append(Paragraph("No cognitive repetition or sundowning clusters logged.", styles["Normal"]))

        doc.build(story)
        return buf.getvalue()

    async def build_doctor_brief_pdf(self, **kwargs: Any) -> bytes:
        return await asyncio.to_thread(self.build_doctor_brief_pdf_sync, **kwargs)


labpulse_agent = LabPulseAgent()
