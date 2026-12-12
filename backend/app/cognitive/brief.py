from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any, Sequence

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.schemas import CognitiveAssessment


DISCLAIMER = (
    "NON-DIAGNOSTIC LONGITUDINAL SCREENING SUPPORT — SHARE WITH QUALIFIED PHYSICIAN. "
    "KutumbOS does NOT diagnose dementia, Alzheimer's disease, or any medical condition. "
    "Acoustic and lexical metrics reflect personal baseline deviation only."
)


def generate_neurologist_brief_pdf(
    patient_name: str,
    age: int,
    assessments: Sequence[CognitiveAssessment],
    medications: Sequence[dict[str, Any]],
    conditions: Sequence[dict[str, Any]],
    slope_per_month: float,
) -> bytes:
    """Generate a clean 1-page Non-Diagnostic Neurologist Speech-Drift Brief PDF."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.4 * cm,
        bottomMargin=1.4 * cm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "BriefTitle",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "BriefSub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
        spaceAfter=8,
    )
    warn_style = ParagraphStyle(
        "WarnBox",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#991b1b"),
        backColor=colors.HexColor("#fef2f2"),
        borderColor=colors.HexColor("#ef4444"),
        borderWidth=0.75,
        borderPadding=6,
        spaceAfter=10,
    )
    h2 = ParagraphStyle(
        "H2",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#1e293b"),
        spaceBefore=8,
        spaceAfter=4,
    )
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9, leading=12.5)

    story = [
        Paragraph("KutumbOS KathaPulse — Longitudinal Speech-Drift Brief", title_style),
        Paragraph(
            f"Patient: <b>{patient_name}</b> (Age {age}) &nbsp;|&nbsp; "
            f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} &nbsp;|&nbsp; "
            f"6-Month Drift Slope: <b>+{slope_per_month:.2f}σ/month</b>",
            sub_style,
        ),
        Paragraph(DISCLAIMER, warn_style),
    ]

    # Active context
    med_list = ", ".join(
        f"{m.get('brand_name', m.get('label'))} ({m.get('generic_salt', '')} {m.get('dosage_mg', '')})"
        for m in medications
    ) or "None recorded"
    cond_list = ", ".join(c.get("label", "") for c in conditions) or "None recorded"
    story.append(Paragraph("Clinical Context (Self-Reported / Extracted)", h2))
    story.append(Paragraph(f"<b>Active Conditions:</b> {cond_list}", body))
    story.append(Paragraph(f"<b>Current Medications:</b> {med_list}", body))
    story.append(Spacer(1, 6))

    # Longitudinal table (latest 6 sessions)
    story.append(Paragraph("Personal-Baseline Biomarker Trajectory (Months 1–6)", h2))
    rows = [
        ["Month / Date", "Session", "Pause Ratio", "Pre-Noun (s)", "MATTR", "Pron/Noun", "RQA", "Z-Score", "Tier"]
    ]
    for a in assessments[-8:]:
        m = a.metrics
        rows.append(
            [
                f"M{a.month} ({a.date[:10]})",
                a.title[:22],
                f"{m.pause_to_speech_ratio:.2f}",
                f"{m.mean_pre_noun_latency:.2f}",
                f"{m.mattr:.2f}",
                f"{m.pronoun_to_noun_ratio:.2f}",
                f"{m.rqa_recurrence_rate:.3f}",
                f"{a.z_composite:+.2f}σ",
                a.triage.value,
            ]
        )

    table = Table(rows, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("ALIGN", (2, 1), (-1, -1), "CENTER"),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 8))

    # Latest acute cliff / anomalies
    latest = assessments[-1] if assessments else None
    if latest:
        story.append(Paragraph("Latest Session Flagged Observations & Timestamped Quotes", h2))
        if latest.acute_cliff_triggered:
            story.append(
                Paragraph(
                    "<b>ACUTE CLIFF FLAG (&gt;2.2σ within 48h):</b> Rapid shift in speech coherence and pause latency "
                    "warrants prompt medical evaluation to rule out reversible causes such as UTI, dehydration, "
                    "electrolyte imbalance (loop diuretic use), or medication interaction.",
                    body,
                )
            )
        for c in latest.contradictions:
            story.append(
                Paragraph(f"• <b>Episodic Contradiction:</b> {c.get('detail')} — <i>\"{c.get('quote', '')}\"</i>", body)
            )
        for r in latest.verbatim_repeats:
            story.append(Paragraph(f"• <b>48h Verbatim Repetition:</b> {r.get('detail')}", body))
        story.append(Spacer(1, 4))
        story.append(
            Paragraph(f"<b>Latest Transcript Excerpt:</b> <i>\"{latest.transcript[:420]}\"</i>", body)
        )

    doc.build(story)
    return buf.getvalue()


def generate_emergency_brief_pdf(
    patient: dict[str, Any],
    medications: Sequence[dict[str, Any]],
    conditions: Sequence[dict[str, Any]],
    incident_summary: str,
    doctor_name: str = "Dr. Srinivas Rao (Cardiologist)",
) -> bytes:
    """1-Page Emergency Medical Brief triggered by VisionGuard fall escalation."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.5 * cm)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("KUTUMBOS EMERGENCY MEDICAL BRIEF — FALL ESCALATION", styles["Heading1"]),
        Paragraph(
            f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | Primary Physician: {doctor_name}",
            styles["Normal"],
        ),
        Spacer(1, 8),
        Paragraph(f"<b>Incident:</b> {incident_summary}", styles["Normal"]),
        Spacer(1, 6),
        Paragraph(
            f"<b>Patient:</b> {patient.get('name', 'Savitri Devi')} | Age: {patient.get('age', 72)} | "
            f"Location: {patient.get('city', 'Vijayawada (Kanuru)')}",
            styles["Normal"],
        ),
        Paragraph(
            f"<b>Known Conditions:</b> {', '.join(c.get('label', '') for c in conditions)}",
            styles["Normal"],
        ),
        Spacer(1, 6),
        Paragraph("<b>Active Medications (Flagged for Duplicate/Diuretic Risk):</b>", styles["Heading3"]),
    ]
    for m in medications:
        story.append(
            Paragraph(
                f"• {m.get('brand_name', m.get('label'))} — {m.get('generic_salt', '')} "
                f"{m.get('dosage_mg', '')} ({m.get('frequency', '')})",
                styles["Normal"],
            )
        )
    story.append(Spacer(1, 10))
    story.append(
        Paragraph(
            "<b>Emergency Contacts:</b> Rahul (Son, Bengaluru) | Ramesh Uncle (Kanuru Neighbor, 4 mins away) | "
            "Lakshmi (Home Attendant).",
            styles["Normal"],
        )
    )
    doc.build(story)
    return buf.getvalue()
