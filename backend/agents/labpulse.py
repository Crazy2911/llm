from __future__ import annotations

import asyncio
import io
import re
from datetime import datetime, timezone
from typing import Any, Optional

from db.sqlite_store import sqlite_store
from rag.engine import rag_engine
from rag.ingestion import ingest_document_zero_pii
from services.gemini_service import gemini_service


_BIOMARKER_PATTERNS: list[tuple[str, str, re.Pattern[str], float, float]] = [
    ("HbA1c", "%", re.compile(r"\bhba1c\b[^0-9]{0,20}(\d+(?:\.\d+)?)", re.I), 4.0, 6.4),
    ("Fasting Glucose", "mg/dL", re.compile(r"\bfasting\s*(?:blood\s*)?(?:glucose|sugar)\b[^0-9]{0,20}(\d+(?:\.\d+)?)", re.I), 70.0, 99.0),
    ("eGFR", "mL/min/1.73m2", re.compile(r"\begfr\b[^0-9]{0,20}(\d+(?:\.\d+)?)", re.I), 60.0, 140.0),
    ("Creatinine", "mg/dL", re.compile(r"\bcreatinine\b[^0-9]{0,20}(\d+(?:\.\d+)?)", re.I), 0.6, 1.2),
    ("LDL Cholesterol", "mg/dL", re.compile(r"\bldl(?:\s*cholesterol)?\b[^0-9]{0,20}(\d+(?:\.\d+)?)", re.I), 0.0, 100.0),
    ("Total Cholesterol", "mg/dL", re.compile(r"\btotal\s*cholesterol\b[^0-9]{0,20}(\d+(?:\.\d+)?)", re.I), 0.0, 200.0),
    ("Triglycerides", "mg/dL", re.compile(r"\btriglycerides?\b[^0-9]{0,20}(\d+(?:\.\d+)?)", re.I), 0.0, 150.0),
    ("TSH", "mIU/L", re.compile(r"\btsh\b[^0-9]{0,20}(\d+(?:\.\d+)?)", re.I), 0.4, 4.5),
    ("Vitamin D", "ng/mL", re.compile(r"\bvitamin\s*d\b[^0-9]{0,20}(\d+(?:\.\d+)?)", re.I), 30.0, 100.0),
    ("Vitamin B12", "pg/mL", re.compile(r"\bvitamin\s*b12\b[^0-9]{0,20}(\d+(?:\.\d+)?)", re.I), 250.0, 900.0),
    ("Hemoglobin", "g/dL", re.compile(r"\b(?:hemoglobin|haemoglobin|hb)\b[^0-9]{0,20}(\d+(?:\.\d+)?)", re.I), 12.0, 16.5),
]


def _classify_status(val: float, low: float, high: float) -> str:
    if val < low:
        return "low"
    if val > high:
        return "high"
    return "normal"


def _extract_labs_deterministic(text: str, doc_name: str, default_date: str) -> list[dict[str, Any]]:
    date_m = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    test_date = date_m.group(1) if date_m else default_date
    found: list[dict[str, Any]] = []
    for name, unit, pat, low, high in _BIOMARKER_PATTERNS:
        m = pat.search(text)
        if m:
            val = float(m.group(1))
            found.append(
                {
                    "test_name": name,
                    "value": val,
                    "unit": unit,
                    "test_date": test_date,
                    "status": _classify_status(val, low, high),
                    "doc_name": doc_name,
                }
            )
    return found


class LabPulseAgent:
    """Module 4: Longitudinal Lab-Trend & Biomarker Interpreter + 1-Page Pre-Doctor Visit Brief PDF."""

    async def upload_lab_report(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        family_id: str,
        member_id: str,
    ) -> dict[str, Any]:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        ingested = await ingest_document_zero_pii(
            file_bytes=file_bytes,
            filename=filename,
            family_id=family_id,
            member_id=member_id,
            corpus_type="lab_report",
        )
        sqlite_store.record_document(
            family_id=family_id,
            member_id=member_id,
            doc_name=filename,
            corpus_type="lab_report",
            pii_scrubbed=ingested["pii_scrubbed"],
            chunks_count=ingested["chunks_indexed"],
            effective_date=today,
        )

        # Structured extraction via Gemini 4 Hydrogen -> deterministic fallback
        extracted_rows: list[dict[str, Any]] = []
        is_img = filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
        mime = "image/png" if filename.lower().endswith(".png") else ("image/jpeg" if is_img else "application/pdf")
        schema = {
            "type": "OBJECT",
            "properties": {
                "biomarkers": {
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "test_name": {"type": "STRING"},
                            "value": {"type": "NUMBER"},
                            "unit": {"type": "STRING"},
                            "test_date": {"type": "STRING"},
                            "status": {"type": "STRING"},
                        },
                    },
                }
            },
        }
        gem = await gemini_service.analyze_multimodal_json(
            prompt=(
                "Extract all numeric clinical lab biomarker rows from this lab report into biomarkers[]: "
                "test_name (canonical e.g. HbA1c, Fasting Glucose, eGFR, Creatinine, LDL Cholesterol, Vitamin B12, TSH, Hemoglobin), "
                "value (number), unit, test_date (YYYY-MM-DD), status (normal|borderline|high|low)."
            ),
            media_bytes=file_bytes,
            mime_type=mime,
            response_schema=schema,
            temperature=0.0,
        )
        if gem and isinstance(gem.get("biomarkers"), list) and gem["biomarkers"]:
            for b in gem["biomarkers"]:
                if isinstance(b, dict) and b.get("test_name") and b.get("value") is not None:
                    extracted_rows.append(
                        {
                            "test_name": str(b["test_name"]).strip(),
                            "value": float(b["value"]),
                            "unit": str(b.get("unit") or "").strip(),
                            "test_date": str(b.get("test_date") or today)[:10],
                            "status": str(b.get("status") or "normal").lower(),
                            "doc_name": filename,
                        }
                    )
        if not extracted_rows:
            extracted_rows = _extract_labs_deterministic(ingested["redacted_text_preview"], filename, today)

        saved = sqlite_store.add_lab_results(family_id, member_id, extracted_rows) if extracted_rows else []
        trends = await self.get_trends(family_id=family_id, member_id=member_id)
        return {
            "doc_name": filename,
            "pii_scrubbed": ingested["pii_scrubbed"],
            "extracted_rows": saved,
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
                        {"date": p["test_date"], "value": p["value"], "status": p["status"], "doc_name": p["doc_name"]}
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
        """Generate a clean 1-Page Pre-Doctor Visit Brief PDF including longitudinal labs, active meds, & SmritiGuard cognitive trends."""
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        labs = sqlite_store.list_lab_results(family_id, member_id)
        meds = sqlite_store.list_medications(family_id, member_id if member_id != "all" else None)
        cog_logs = sqlite_store.list_cognitive_logs(family_id, member_id if member_id != "all" else None)

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=34, bottomMargin=34)
        styles = getSampleStyleSheet()
        story = [
            Paragraph(f"<b>KutumbOS — 1-Page Pre-Doctor Visit Brief</b>", styles["Title"]),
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

        if labs:
            tbl_data = [["Date", "Biomarker", "Value", "Status", "Source"]]
            for r in labs[-10:]:
                tbl_data.append([r["test_date"], r["test_name"], f"{r['value']} {r['unit']}", r["status"].upper(), r["doc_name"][:28]])
            t = Table(tbl_data, colWidths=[72, 115, 95, 70, 165])
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2E7D5B")),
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
                tk = c.get("topic_key") or "general"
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
                story.append(Paragraph(f"• [{c['created_at'][:10]}] \"{c['question_text'][:100]}\" — {c['detail'][:110]}", styles["Normal"]))
        else:
            story.append(Paragraph("No cognitive repetition or sundowning clusters logged.", styles["Normal"]))

        doc.build(story)
        return buf.getvalue()

    async def build_doctor_brief_pdf(self, **kwargs: Any) -> bytes:
        return await asyncio.to_thread(self.build_doctor_brief_pdf_sync, **kwargs)


labpulse_agent = LabPulseAgent()
