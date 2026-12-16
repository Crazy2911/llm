from __future__ import annotations

import re
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


class DocumentClassification(BaseModel):
    category: Literal[
        "prescription",
        "lab_report",
        "hospital_bill",
        "fridge_photo",
        "policy_vault",
        "textbook",
    ]
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    reason: str = Field(default="")


class SpatialPIIBox(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    box_2d: list[int] = Field(min_length=4, max_length=4)

    @field_validator("box_2d")
    @classmethod
    def validate_box_coords(cls, v: list[int]) -> list[int]:
        if len(v) != 4:
            raise ValueError("box_2d must have 4 ints [ymin, xmin, ymax, xmax]")
        ymin, xmin, ymax, xmax = [int(x) for x in v]
        if not (0 <= ymin < ymax <= 1000 and 0 <= xmin < xmax <= 1000):
            raise ValueError("box_2d coordinates must satisfy 0 <= min < max <= 1000")
        return [ymin, xmin, ymax, xmax]


class SpatialPIIResponse(BaseModel):
    boxes: list[SpatialPIIBox] = Field(default_factory=list)


class BiomarkerItem(BaseModel):
    test_name: str = Field(min_length=1)
    result_value: float
    unit: str = ""
    reference_range: str = ""
    status: Literal["normal", "borderline", "high", "low"] = "normal"

    @field_validator("result_value", mode="before")
    @classmethod
    def coerce_numeric_result(cls, v: Any) -> float:
        if isinstance(v, (int, float)):
            return float(v)
        s = str(v or "").strip()
        m = re.search(r"[-+]?\d+(?:\.\d+)?", s)
        if not m:
            raise ValueError(f"Non-numeric biomarker result: {s!r}")
        return float(m.group(0))

    @field_validator("status", mode="before")
    @classmethod
    def normalize_status(cls, v: Any) -> str:
        low = str(v or "normal").strip().lower()
        if low in ("normal", "borderline", "high", "low"):
            return low
        if any(k in low for k in ("elev", "crit", "above", "positive", "abnormal")):
            return "high"
        if any(k in low for k in ("below", "defic", "reduc")):
            return "low"
        if any(k in low for k in ("prediab", "border", "mild")):
            return "borderline"
        return "normal"


class LabReportExtraction(BaseModel):
    patient_name: str = ""
    report_date: str = ""
    lab_name: str = ""
    biomarkers: list[BiomarkerItem] = Field(default_factory=list)


class BillLineItem(BaseModel):
    description: str = Field(min_length=1)
    qty: int = Field(default=1, ge=1)
    unit_price_inr: float = Field(default=0.0, ge=0.0)
    amount_inr: float = Field(ge=0.0)


class HospitalBillExtraction(BaseModel):
    hospital_name: str = ""
    bill_no: str = ""
    bill_date: str = ""
    patient_name: str = ""
    line_items: list[BillLineItem] = Field(default_factory=list)
    grand_total: float = Field(default=0.0, ge=0.0)


class FridgeVisionExtraction(BaseModel):
    detected_ingredients: list[str] = Field(default_factory=list)
    packaged_labels: list[str] = Field(default_factory=list)
    unreadable_reason: str = ""


class PolicyVaultExtraction(BaseModel):
    category: str = "Health Insurance"
    title: str = ""
    provider: str = ""
    policy_number: str = ""
    expiry_date: str = ""
    nominee: str = ""
    coverage_inr: int = Field(default=0, ge=0)
    covered_conditions: list[str] = Field(default_factory=list)
    summary: str = ""


class ScribedMedicationItem(BaseModel):
    brand_name: str = Field(min_length=1)
    generic_salt: str = ""
    dosage: str = ""
    schedule_code: str = "1-0-0"
    slots: list[str] = Field(default_factory=lambda: ["Morning"])


class ConsultationScribeExtraction(BaseModel):
    stopped_drugs: list[str] = Field(default_factory=list)
    updated_medications: list[ScribedMedicationItem] = Field(default_factory=list)
    dosage_changes: list[str] = Field(default_factory=list)
    follow_ups: list[str] = Field(default_factory=list)
    mentioned_drugs: list[str] = Field(default_factory=list)
    plain_summary: str = ""
