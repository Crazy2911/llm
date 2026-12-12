from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.audio.synth import generate_synthetic_scam_wav
from app.config import SAMPLE_DATA_DIR


def generate_discharge_summary_pdf(out_path: Path) -> None:
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.5 * cm,
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph("VIJAYAWADA HEART & MULTI-SPECIALITY HOSPITAL — DISCHARGE SUMMARY", styles["Heading2"]),
        Spacer(1, 6),
        Paragraph(
            "<b>Patient Name:</b> Savitri Devi Sharma &nbsp;&nbsp; <b>Age/Sex:</b> 72 / Female<br/>"
            "<b>Aadhaar Number:</b> 4829 7310 6542 &nbsp;&nbsp; <b>PAN:</b> ABZPS7291K<br/>"
            "<b>Medical Record ID:</b> MRN-VJA-908412 &nbsp;&nbsp; <b>Phone:</b> +91 98480 55123<br/>"
            "<b>Email:</b> savitri.kanuru@example.com &nbsp;&nbsp; <b>Address:</b> Door 14-2-88, Kanuru, Vijayawada, AP 520007<br/>"
            "<b>Attending Consultant:</b> Dr. Srinivas Rao (Senior Cardiologist)",
            styles["Normal"],
        ),
        Spacer(1, 10),
        Paragraph("<b>Admission Reason:</b> Mild pedal edema, elevated BP (156/92 mmHg), heat fatigue.", styles["Normal"]),
        Paragraph(
            "<b>Discharge Labs:</b> Serum Creatinine 1.18 mg/dL, eGFR 52 mL/min, Potassium 3.6 mEq/L, HbA1c 7.1%.",
            styles["Normal"],
        ),
        Spacer(1, 10),
        Paragraph("<b>PRESCRIBED DISCHARGE MEDICATIONS:</b>", styles["Heading3"]),
    ]

    med_rows = [
        ["Brand Name", "Generic Salt", "Dosage", "Frequency", "Timing"],
        ["Frusenex 40mg", "Furosemide", "40mg", "Once daily", "Morning after breakfast"],
        ["Telma 40mg", "Telmisartan", "40mg", "Once daily", "Morning"],
        ["Glycomet 500mg", "Metformin", "500mg", "Twice daily", "After breakfast & dinner"],
        ["Ecosprin 75mg", "Aspirin", "75mg", "Once daily", "After lunch"],
        ["Atorva 10mg", "Atorvastatin", "10mg", "Once daily", "Bedtime (Night)"],
        ["Pan 40mg", "Pantoprazole", "40mg", "Once daily", "Before breakfast"],
    ]
    tbl = Table(med_rows, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 12))
    story.append(
        Paragraph(
            "<b>Follow-up Advice:</b> Monitor standing blood pressure daily. Avoid heat exposure. "
            "Continue routine home medications unless advised otherwise by cardiologist. "
            "Emergency Contact: Rahul Sharma (+91 98765 43210).",
            styles["Normal"],
        )
    )
    doc.build(story)


def generate_hospital_bill_pdf(out_path: Path) -> None:
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.5 * cm,
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph("VIJAYAWADA HEART & MULTI-SPECIALITY HOSPITAL — FINAL ITEMIZED BILL", styles["Heading2"]),
        Paragraph(
            "Patient: Savitri Devi Sharma | MRN-VJA-908412 | Admission: 2026-12-08 to 2026-12-10 | Bill No: INV-2026-4419",
            styles["Normal"],
        ),
        Spacer(1, 10),
    ]
    rows = [
        ["Date", "Item Description", "Qty", "Unit Price (INR)", "Total (INR)"],
        ["2026-12-08", "Cardiology Ward Room Charge (Semi-Private)", "2", "4500", "9000"],
        ["2026-12-08", "ECG 12-Lead Diagnostic Panel", "1", "850", "850"],
        ["2026-12-08", "ECG 12-Lead Diagnostic Panel", "1", "850", "850"],  # Duplicate line item!
        ["2026-12-09", "Comprehensive Metabolic & Renal Panel", "1", "2200", "2200"],
        ["2026-12-09", "PPE Kit & Isolation Consumable Pack", "2", "2400", "4800"],  # Inflated vs 800 cap!
        ["2026-12-09", "Pulse Oximeter Probe (Disposable)", "1", "3600", "3600"],  # Inflated vs 1200 cap!
        ["2026-12-09", "IV Cannula & Infusion Set", "2", "300", "600"],
        ["2026-12-10", "Cardiologist Consultation Round", "2", "1200", "2400"],
        ["2026-12-10", "Cardiologist Consultation Round", "2", "1200", "2400"],  # Duplicate line item!
        ["2026-12-10", "Pharmacy Discharge Medications", "1", "1850", "1850"],
        ["", "GRAND TOTAL BILLED", "", "", "28550"],
    ]
    tbl = Table(rows, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#e2e8f0")),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 10))
    story.append(
        Paragraph(
            "<b>Insurance Note:</b> Standard non-medical consumables, administrative admission fees, and "
            "room-rent proportionate deduction clause may apply under private retail policies unless enrolled "
            "under Ayushman Bharat PM-JAY Senior 70+ cashless package.",
            styles["Normal"],
        )
    )
    doc.build(story)


def generate_prescription_image(out_path: Path) -> None:
    """Create a realistic prescription slip PNG with PII header so MaskVault shows side-by-side visual redaction."""
    img = Image.new("RGB", (780, 440), color=(248, 250, 252))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    # Header bar
    draw.rectangle([0, 0, 780, 62], fill=(15, 23, 42))
    draw.text((24, 22), "VIJAYAWADA HEART HOSPITAL — DISCHARGE PRESCRIPTION SLIP", fill=(255, 255, 255), font=font)

    # PII block (MaskVault will blur/redact these exact bounding boxes on the image!)
    draw.rectangle([20, 78, 760, 178], outline=(203, 213, 225), width=2, fill=(241, 245, 249))
    draw.text((34, 90), "Patient: Savitri Devi Sharma          Age: 72F", fill=(15, 23, 42), font=font)
    draw.text((34, 114), "Aadhaar: 4829 7310 6542              PAN: ABZPS7291K", fill=(15, 23, 42), font=font)
    draw.text((34, 138), "Phone: +91 98480 55123               MRN: MRN-VJA-908412", fill=(15, 23, 42), font=font)
    draw.text((34, 158), "Address: 14-2-88 Kanuru, Vijayawada  Email: savitri.kanuru@example.com", fill=(15, 23, 42), font=font)

    # Rx section (preserved cleanly after MaskVault redaction)
    draw.text((28, 198), "Rx — DISCHARGE MEDICATIONS:", fill=(30, 41, 59), font=font)
    rx_lines = [
        "1. Tab. Frusenex 40mg (Furosemide)   — 1 tab Morning after breakfast [NEW]",
        "2. Tab. Telma 40mg (Telmisartan)     — 1 tab Morning",
        "3. Tab. Glycomet 500mg (Metformin)   — 1 tab Twice daily after meals",
        "4. Tab. Ecosprin 75mg (Aspirin)      — 1 tab After lunch",
        "5. Tab. Atorva 10mg (Atorvastatin)   — 1 tab Bedtime",
        "6. Tab. Pan 40mg (Pantoprazole)      — 1 tab Before breakfast",
    ]
    y = 226
    for line in rx_lines:
        draw.text((36, y), line, fill=(15, 23, 42), font=font)
        y += 28

    draw.text((36, 404), "Signed: Dr. Srinivas Rao, MD DM (Cardiology)", fill=(71, 85, 105), font=font)
    img.save(out_path, format="PNG")


def ensure_sample_files() -> dict[str, Path]:
    SAMPLE_DATA_DIR.mkdir(parents=True, exist_ok=True)
    discharge_pdf = SAMPLE_DATA_DIR / "discharge_summary_savitri.pdf"
    bill_pdf = SAMPLE_DATA_DIR / "hospital_bill_sample.pdf"
    rx_img = SAMPLE_DATA_DIR / "prescription_strip.png"
    scam_wav = SAMPLE_DATA_DIR / "scam_call.wav"
    fridge_json = SAMPLE_DATA_DIR / "fridge_items.json"

    if not discharge_pdf.exists():
        generate_discharge_summary_pdf(discharge_pdf)
    if not bill_pdf.exists():
        generate_hospital_bill_pdf(bill_pdf)
    if not rx_img.exists():
        generate_prescription_image(rx_img)
    if not scam_wav.exists():
        generate_synthetic_scam_wav(scam_wav)
    if not fridge_json.exists():
        fridge_json.write_text(
            json.dumps(
                {
                    "ingredients": [
                        "Fresh Spinach (Palak)",
                        "Yellow Moong Dal",
                        "Paneer (Cottage Cheese)",
                        "Steel-cut Oats",
                        "Curd (Yogurt)",
                        "Cucumber",
                        "Ripe Bananas",
                        "Roasted Pumpkin Seeds",
                    ]
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    return {
        "discharge_pdf": discharge_pdf,
        "bill_pdf": bill_pdf,
        "rx_img": rx_img,
        "scam_wav": scam_wav,
        "fridge_json": fridge_json,
    }


if __name__ == "__main__":
    ensure_sample_files()
    print("Generated sample_data files successfully.")
