from __future__ import annotations

import asyncio
import io
import json
import logging
import re
import time
from typing import Any, Optional, Type, TypeVar

import numpy as np
from PIL import Image
from pydantic import BaseModel

from app.config import settings
from services.schemas import (
    ConsultationScribeExtraction,
    DocumentClassification,
    FridgeVisionExtraction,
    HospitalBillExtraction,
    LabReportExtraction,
    PolicyVaultExtraction,
    SpatialPIIResponse,
)

TModel = TypeVar("TModel", bound=BaseModel)

logger = logging.getLogger(__name__)


class GeminiService:
    """
    Unified Google Gemini provider via `google-genai` SDK:
      - Primary multimodal vision, structured JSON extraction, Search Grounding, and reasoning:
        `gemini-4-hydrogen` (configurable via GEMINI_MODEL)
      - Dense semantic embeddings: `gemini-embedding-001` (configurable via GEMINI_EMBED_MODEL)
    """

    def __init__(self) -> None:
        self._client = None
        self._cooldown_until: float = 0.0
        self.last_error: str = ""

    def _record_error(self, context: str, exc: Exception) -> str:
        msg = str(exc)
        if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
            concise = f"Gemini quota exceeded (429 RESOURCE_EXHAUSTED) during {context}"
        elif "404" in msg or "NOT_FOUND" in msg:
            concise = f"Gemini model unavailable (404 NOT_FOUND) during {context}"
        elif "API_KEY" in msg.upper() or "403" in msg or "401" in msg:
            concise = f"Gemini API key invalid/unauthorized during {context}"
        else:
            concise = f"{type(exc).__name__} during {context}: {msg[:180]}"
        self.last_error = concise
        logger.exception("Gemini %s failed: %s", context, concise)
        return concise

    @staticmethod
    def _prepare_image_bytes(media_bytes: bytes, mime_type: str) -> tuple[bytes, str]:
        """Convert image uploads to bounded RGB JPEG bytes (max side <= 1600px) so Vision handles RGBA/large PNGs cleanly."""
        if not media_bytes or not (mime_type or "").lower().startswith("image/"):
            return media_bytes, mime_type
        try:
            img = Image.open(io.BytesIO(media_bytes)).convert("RGB")
            w, h = img.size
            if max(w, h) > 1600:
                scale = 1600.0 / float(max(w, h))
                img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=90)
            return buf.getvalue(), "image/jpeg"
        except Exception:
            return media_bytes, mime_type

    @property
    def is_configured(self) -> bool:
        return bool((settings.gemini_api_key or "").strip())

    def _in_cooldown(self) -> bool:
        return time.monotonic() < self._cooldown_until

    def _trip_cooldown_if_unavailable(self, exc: Exception) -> None:
        msg = str(exc)
        if "503" in msg or "UNAVAILABLE" in msg or "429" in msg or "RESOURCE_EXHAUSTED" in msg:
            self._cooldown_until = time.monotonic() + 20.0

    def _get_client(self, ignore_cooldown: bool = False):
        if not self.is_configured:
            self.last_error = "Missing GEMINI_API_KEY in environment"
            return None
        if not ignore_cooldown and self._in_cooldown():
            self.last_error = "Gemini temporarily in cooldown after rate-limit/503"
            return None
        if self._client is None:
            from google import genai
            from google.genai import types

            self._client = genai.Client(
                api_key=settings.gemini_api_key.strip(),
                http_options=types.HttpOptions(timeout=10_000),
            )
        return self._client

    @staticmethod
    def _extract_json(raw: str) -> Any:
        text = (raw or "").strip()
        if not text:
            return None
        # Strip markdown fences if present
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
        text = re.sub(r"\s*```$", "", text)
        try:
            return json.loads(text)
        except Exception:
            pass
        m = re.search(r"(\{.*\}|\[.*\])", text, re.S)
        if m:
            try:
                return json.loads(m.group(1))
            except Exception:
                return None
        return None

    async def generate_text(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        use_search_grounding: bool = False,
        temperature: float = 0.2,
    ) -> Optional[dict[str, Any]]:
        """Generate text with optional Google Search grounding via gemini-4-hydrogen."""
        client = self._get_client()
        if client is None:
            return None

        def _call() -> dict[str, Any]:
            from google.genai import types

            cfg_kwargs: dict[str, Any] = {"temperature": temperature}
            if system_instruction:
                cfg_kwargs["system_instruction"] = system_instruction
            if use_search_grounding:
                cfg_kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]

            resp = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(**cfg_kwargs),
            )
            text = (getattr(resp, "text", None) or "").strip()
            sources: list[dict[str, str]] = []
            try:
                cands = getattr(resp, "candidates", None) or []
                if cands:
                    gm = getattr(cands[0], "grounding_metadata", None)
                    chunks = getattr(gm, "grounding_chunks", None) or []
                    for ch in chunks[:6]:
                        web = getattr(ch, "web", None)
                        if web:
                            sources.append(
                                {
                                    "title": str(getattr(web, "title", "") or ""),
                                    "url": str(getattr(web, "uri", "") or ""),
                                }
                            )
            except Exception:
                pass
            return {"text": text, "sources": sources, "model": settings.gemini_model}

        try:
            return await asyncio.wait_for(asyncio.to_thread(_call), timeout=12.0)
        except Exception as exc:
            self._trip_cooldown_if_unavailable(exc)
            logger.warning("Gemini generate_text failed (%s): %s", type(exc).__name__, exc)
            return None

    async def analyze_multimodal_json(
        self,
        prompt: str,
        media_bytes: Optional[bytes] = None,
        mime_type: Optional[str] = None,
        response_schema: Optional[dict[str, Any]] = None,
        system_instruction: Optional[str] = None,
        temperature: float = 0.1,
    ) -> Optional[dict[str, Any]]:
        """Send text + optional PDF/image bytes directly to gemini-4-hydrogen with structured JSON output."""
        client = self._get_client()
        if client is None:
            return None

        norm_bytes, norm_mime = self._prepare_image_bytes(media_bytes or b"", mime_type or "")

        def _call(model_name: str) -> Optional[dict[str, Any]]:
            from google.genai import types

            parts: list[Any] = [prompt]
            if norm_bytes and norm_mime:
                parts.append(types.Part.from_bytes(data=norm_bytes, mime_type=norm_mime))

            cfg_kwargs: dict[str, Any] = {
                "temperature": temperature,
                "response_mime_type": "application/json",
            }
            if system_instruction:
                cfg_kwargs["system_instruction"] = system_instruction
            if response_schema:
                cfg_kwargs["response_schema"] = response_schema

            resp = client.models.generate_content(
                model=model_name,
                contents=parts,
                config=types.GenerateContentConfig(**cfg_kwargs),
            )
            parsed = self._extract_json(getattr(resp, "text", "") or "")
            if isinstance(parsed, dict):
                self.last_error = ""
                return parsed
            return None

        try:
            return await asyncio.wait_for(asyncio.to_thread(_call, settings.gemini_model), timeout=14.0)
        except Exception as exc:
            msg = str(exc)
            if ("404" in msg or "429" in msg or "RESOURCE_EXHAUSTED" in msg) and settings.gemini_model != settings.gemini_vision_model:
                try:
                    return await asyncio.wait_for(
                        asyncio.to_thread(_call, settings.gemini_vision_model), timeout=14.0
                    )
                except Exception as exc2:
                    exc = exc2
            self._trip_cooldown_if_unavailable(exc)
            self._record_error("analyze_multimodal_json", exc)
            return None

    async def analyze_multimodal_pydantic(
        self,
        prompt: str,
        pydantic_model: Type[TModel],
        media_bytes: Optional[bytes] = None,
        mime_type: Optional[str] = None,
        system_instruction: Optional[str] = None,
        temperature: float = 0.0,
        model_override: Optional[str] = None,
    ) -> Optional[TModel]:
        """Strict Pydantic extraction (567-labs/instructor pattern) using Gemini response_schema."""
        client = self._get_client()
        if client is None:
            return None

        target_model = model_override or settings.gemini_vision_model
        norm_bytes, norm_mime = self._prepare_image_bytes(media_bytes or b"", mime_type or "")

        def _call(model_name: str) -> Optional[TModel]:
            from google.genai import types

            parts: list[Any] = [prompt]
            if norm_bytes and norm_mime:
                parts.append(types.Part.from_bytes(data=norm_bytes, mime_type=norm_mime))

            cfg_kwargs: dict[str, Any] = {
                "temperature": temperature,
                "response_mime_type": "application/json",
                "response_schema": pydantic_model,
            }
            if system_instruction:
                cfg_kwargs["system_instruction"] = system_instruction

            resp = client.models.generate_content(
                model=model_name,
                contents=parts,
                config=types.GenerateContentConfig(**cfg_kwargs),
            )
            parsed_obj = getattr(resp, "parsed", None)
            if isinstance(parsed_obj, pydantic_model):
                self.last_error = ""
                return parsed_obj
            raw_json = self._extract_json(getattr(resp, "text", "") or "")
            if isinstance(raw_json, dict):
                self.last_error = ""
                return pydantic_model.model_validate(raw_json)
            if isinstance(raw_json, list):
                if len(raw_json) == 1 and isinstance(raw_json[0], dict):
                    self.last_error = ""
                    return pydantic_model.model_validate(raw_json[0])
                list_fields = [k for k, f in pydantic_model.model_fields.items() if "list" in str(f.annotation)]
                if list_fields:
                    self.last_error = ""
                    return pydantic_model.model_validate({list_fields[0]: raw_json})
            return None

        try:
            return await asyncio.wait_for(asyncio.to_thread(_call, target_model), timeout=16.0)
        except Exception as exc:
            msg = str(exc)
            if ("404" in msg or "NOT_FOUND" in msg) and target_model != "gemini-3.5-flash-lite":
                try:
                    return await asyncio.wait_for(
                        asyncio.to_thread(_call, "gemini-3.5-flash-lite"), timeout=16.0
                    )
                except Exception as exc2:
                    exc = exc2
            self._trip_cooldown_if_unavailable(exc)
            self._record_error(f"analyze_multimodal_pydantic({pydantic_model.__name__})", exc)
            return None

    async def classify_document_upload(
        self,
        file_bytes: bytes,
        mime_type: str,
        filename: str = "",
        ocr_preview: str = "",
    ) -> Optional[DocumentClassification]:
        prompt = (
            f"Classify this uploaded Indian family file (filename={filename!r}, mime={mime_type}) into EXACTLY one category:\n"
            "- 'prescription': doctor Rx, medication strips, or hospital discharge summary\n"
            "- 'lab_report': diagnostic pathology/blood test report (HbA1c, Creatinine, Cholesterol, CBC, TSH, eGFR)\n"
            "- 'hospital_bill': itemized hospital invoice, medical bill, or pharmacy receipt\n"
            "- 'fridge_photo': photograph of refrigerator shelves, groceries, vegetables, packaged food, or kitchen counter\n"
            "- 'policy_vault': health/life insurance policy, RC, property deed, or nominee certificate\n"
            "- 'textbook': school textbook/NCERT chapter or study worksheet\n"
            + (f"\nExtracted OCR preview:\n{ocr_preview[:1200]}" if ocr_preview.strip() else "")
        )
        return await self.analyze_multimodal_pydantic(
            prompt=prompt,
            pydantic_model=DocumentClassification,
            media_bytes=file_bytes,
            mime_type=mime_type,
            temperature=0.0,
        )

    async def detect_spatial_pii_boxes(
        self,
        image_bytes: bytes,
        mime_type: str = "image/png",
    ) -> Optional[SpatialPIIResponse]:
        prompt = (
            "Locate ALL sensitive PII on this document image and return normalized bounding boxes [ymin, xmin, ymax, xmax] in 0..1000 scale.\n"
            "REDACT strictly:\n"
            "- Patient full names (printed or handwritten), Doctor names (Dr. ...), Policy Holder names\n"
            "- Clinic/home street addresses, PIN codes\n"
            "- Phone/mobile/landline numbers, email addresses\n"
            "- Medical Registration IDs / UHID / MRN / Bill patient IDs / Aadhaar / PAN\n"
            "- Handwritten signatures and doctor/clinic rubber stamps\n"
            "NEVER redact: age, gender, vitals, dates, medication names/dosages, lab biomarker names/values/reference ranges, or hospital bill line item descriptions/prices."
        )
        return await self.analyze_multimodal_pydantic(
            prompt=prompt,
            pydantic_model=SpatialPIIResponse,
            media_bytes=image_bytes,
            mime_type=mime_type,
            temperature=0.0,
        )

    async def extract_lab_report(
        self,
        file_bytes: bytes,
        mime_type: str,
        text_hint: str = "",
    ) -> Optional[LabReportExtraction]:
        prompt = (
            "Extract EVERY clinical lab test row accurately from this Indian pathology/lab report table.\n"
            "Rules:\n"
            "- Extract ALL rows present in the table (HbA1c, Fasting Glucose, Hemoglobin (Hb), Total Cholesterol, LDL Cholesterol, HDL Cholesterol, Triglycerides, Serum Creatinine, eGFR, TSH, Vitamin D, Vitamin B12).\n"
            "- Put the patient's numeric observed result in `result_value` (NEVER put the reference range OR unit numbers like `1.73` or `3` from `mL/min/1.73m2` into `result_value` — e.g. `eGFR 68 mL/min/1.73m2` MUST give `result_value: 68`).\n"
            "- Put the printed reference range string in `reference_range` (e.g. '0.7 - 1.3', '> 60').\n"
            "- Keep `HbA1c` / `Glycosylated Hemoglobin` distinct from `Hemoglobin`.\n"
            "- Extract `patient_name`, `report_date` (YYYY-MM-DD), and `lab_name`."
            + (f"\nOCR text hint:\n{text_hint[:2500]}" if text_hint.strip() else "")
        )
        return await self.analyze_multimodal_pydantic(
            prompt=prompt,
            pydantic_model=LabReportExtraction,
            media_bytes=file_bytes,
            mime_type=mime_type,
            temperature=0.0,
        )

    async def extract_policy_document(
        self,
        file_bytes: Optional[bytes],
        mime_type: str,
        text_hint: str = "",
    ) -> Optional[PolicyVaultExtraction]:
        prompt = (
            "Extract structured Indian insurance or legal vault metadata from this uploaded document or photo.\n"
            "Rules:\n"
            "- `title`: exact policy product name from the document header (e.g. 'Star Health — Senior Citizens Red Carpet Policy'). Never invent generic names.\n"
            "- `provider`: insurer/issuer name.\n"
            "- `policy_number`: policy/ID number if printed.\n"
            "- `expiry_date`: YYYY-MM-DD if printed.\n"
            "- `nominee`: full nominee string if present (e.g. 'Rahul (Son, Age 32)'), or '' if missing.\n"
            "- `coverage_inr`: sum insured / coverage integer in INR.\n"
            "- `covered_conditions`: diseases, conditions, or procedures explicitly covered.\n"
            + (f"\nExtracted text:\n{text_hint[:2500]}" if text_hint.strip() else "")
        )
        return await self.analyze_multimodal_pydantic(
            prompt=prompt,
            pydantic_model=PolicyVaultExtraction,
            media_bytes=file_bytes if file_bytes else None,
            mime_type=mime_type if file_bytes else None,
            temperature=0.0,
        )

    async def extract_consultation_scribe(
        self,
        transcript: str,
        language: str = "auto",
    ) -> Optional[ConsultationScribeExtraction]:
        prompt = (
            f"Extract structured medication & follow-up orders from this Indian clinic consultation ({language}):\n"
            f"{transcript}\n"
            "Return JSON with `stopped_drugs`, `updated_medications` (brand_name, generic_salt, dosage, schedule_code, slots), "
            "`dosage_changes`, `follow_ups`, `mentioned_drugs`, `plain_summary`."
        )
        return await self.analyze_multimodal_pydantic(
            prompt=prompt,
            pydantic_model=ConsultationScribeExtraction,
            temperature=0.0,
        )

    async def extract_hospital_bill(
        self,
        file_bytes: bytes,
        mime_type: str,
        text_hint: str = "",
    ) -> Optional[HospitalBillExtraction]:
        prompt = (
            "Extract all itemized billing rows from this Indian hospital invoice/bill.\n"
            "Extract `hospital_name`, `bill_no`, `bill_date` (YYYY-MM-DD), `patient_name`, `grand_total`, "
            "and every charge into `line_items` (`description`, `qty`, `unit_price_inr`, `amount_inr`). "
            "Do NOT include subtotal/grand total summary lines inside `line_items`."
            + (f"\nOCR text:\n{text_hint[:2500]}" if text_hint.strip() else "")
        )
        return await self.analyze_multimodal_pydantic(
            prompt=prompt,
            pydantic_model=HospitalBillExtraction,
            media_bytes=file_bytes,
            mime_type=mime_type,
            temperature=0.0,
        )

    async def extract_fridge_items(
        self,
        image_bytes: bytes,
        mime_type: str = "image/jpeg",
    ) -> Optional[FridgeVisionExtraction]:
        prompt = (
            "List ONLY the food ingredients, produce, and packaged food/beverage labels clearly visible in this photo "
            "(for example: Peanut Butter, Mixed Nuts, Soy Sauce, Mango Pickle, Milk, Curd, Paneer, Eggs, Prawns, Soy Tofu, "
            "Mango Juice, Rice, Dal, Palak, Lauki, Bhindi, Tomatoes, Carrots, Lemons).\n"
            "Do NOT guess or add any items that are not visible in the image. "
            "If no food items are visible or the photo is unreadable, leave `detected_ingredients` empty and fill `unreadable_reason`."
        )
        return await self.analyze_multimodal_pydantic(
            prompt=prompt,
            pydantic_model=FridgeVisionExtraction,
            media_bytes=image_bytes,
            mime_type=mime_type,
            temperature=0.0,
        )

    async def ocr_image_vision(self, image_bytes: bytes, mime_type: str = "image/png") -> str:
        """Transcribe clean readable text from an image or scanned PDF via Gemini Vision."""
        client = self._get_client()
        if client is None or not image_bytes:
            return ""

        norm_bytes, norm_mime = self._prepare_image_bytes(image_bytes, mime_type)

        def _call() -> str:
            from google.genai import types

            resp = client.models.generate_content(
                model=settings.gemini_vision_model,
                contents=[
                    "Transcribe all legible text, tables, and numbers from this document cleanly line-by-line. Return plain text only.",
                    types.Part.from_bytes(data=norm_bytes, mime_type=norm_mime),
                ],
                config=types.GenerateContentConfig(temperature=0.0),
            )
            txt = (getattr(resp, "text", None) or "").strip()
            if txt:
                self.last_error = ""
            return txt

        try:
            return await asyncio.wait_for(asyncio.to_thread(_call), timeout=15.0)
        except Exception as exc:
            self._trip_cooldown_if_unavailable(exc)
            self._record_error("ocr_image_vision", exc)
            return ""

    async def analyze_medical_document(
        self,
        file_bytes: bytes,
        mime_type: str = "application/pdf",
        doc_hint: str = "discharge",
    ) -> Optional[dict[str, Any]]:
        """
        Send uploaded prescription, discharge summary, or hospital bill PDF/image directly to
        gemini-4-hydrogen with strict structured JSON schema output.
        """
        schema = {
            "type": "OBJECT",
            "properties": {
                "document_type": {"type": "STRING"},
                "hospital_name": {"type": "STRING"},
                "bill_date": {"type": "STRING"},
                "medications": {
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "brand_name": {"type": "STRING"},
                            "generic_salt": {"type": "STRING"},
                            "dosage_mg": {"type": "STRING"},
                            "frequency": {"type": "STRING"},
                            "timing": {"type": "STRING"},
                        },
                    },
                },
                "detected_conditions": {"type": "ARRAY", "items": {"type": "STRING"}},
                "drug_interactions": {"type": "ARRAY", "items": {"type": "STRING"}},
                "bill_items": {
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "description": {"type": "STRING"},
                            "qty": {"type": "INTEGER"},
                            "amount": {"type": "NUMBER"},
                        },
                    },
                },
                "overcharges": {"type": "ARRAY", "items": {"type": "STRING"}},
                "plain_language_summary": {"type": "STRING"},
            },
        }
        prompt = (
            f"Analyze this Indian medical document (hint={doc_hint}). "
            "Classify document_type as one of: 'prescription', 'discharge', 'bill', or 'fridge'. "
            "Extract all medications with exact brand_name, generic_salt (Indian brand mapping e.g. Dolo->Paracetamol, "
            "Lasix/Frusenex->Furosemide, Telma/Telmikind->Telmisartan, Glycomet->Metformin, Ecosprin->Aspirin), "
            "dosage_mg, frequency, and timing (Morning/Afternoon/Night). "
            "Extract any diagnosed medical conditions into detected_conditions[] (e.g., Hypertension, Type 2 Diabetes, CKD, Mild Asthma). "
            "List any potential drug_interactions[] or duplicate salts. "
            "If this is a hospital bill, extract all line items into bill_items[] (description, qty, amount in INR), "
            "the actual invoice bill_date (YYYY-MM-DD), hospital_name, and flag IRDAI List II non-payable consumables "
            "or inflated MRP overcharges in overcharges[]. "
            "Provide a warm, non-diagnostic plain_language_summary for a family caregiver."
        )
        return await self.analyze_multimodal_json(
            prompt=prompt,
            media_bytes=file_bytes,
            mime_type=mime_type,
            response_schema=schema,
            system_instruction=(
                "You are KutumbOS Clinical Document & Billing Extractor. Be strictly factual, never diagnose, "
                "never invent items not present in the document, and return valid JSON matching the schema."
            ),
        )

    async def analyze_fridge_indian_cuisine(
        self,
        image_bytes: bytes,
        mime_type: str = "image/jpeg",
        family_members: Optional[list[dict[str, Any]]] = None,
    ) -> Optional[dict[str, Any]]:
        """Identify Indian kitchen/fridge ingredients via gemini-4-hydrogen and build dual-diet meal plan."""
        members_desc = json.dumps(family_members or [], ensure_ascii=False)
        schema = {
            "type": "OBJECT",
            "properties": {
                "detected_ingredients": {"type": "ARRAY", "items": {"type": "STRING"}},
                "blocked_allergens": {"type": "ARRAY", "items": {"type": "STRING"}},
                "allergen_alert": {"type": "STRING"},
                "shared_base_meal": {"type": "STRING"},
                "elder_adaptation": {
                    "type": "OBJECT",
                    "properties": {
                        "target": {"type": "STRING"},
                        "modifications": {"type": "ARRAY", "items": {"type": "STRING"}},
                        "avoided": {"type": "ARRAY", "items": {"type": "STRING"}},
                    },
                },
                "child_adaptation": {
                    "type": "OBJECT",
                    "properties": {
                        "target": {"type": "STRING"},
                        "modifications": {"type": "ARRAY", "items": {"type": "STRING"}},
                        "allergen_check": {"type": "STRING"},
                    },
                },
            },
        }
        prompt = (
            "Inspect this fridge or kitchen photo with deep Indian culinary awareness. "
            "Accurately recognize Indian ingredients such as paneer, curd/dahi, fresh coriander/dhania, "
            "curry leaves, dal, chapati/roti, idli/dosa batter, peanut chutney (palli pachadi), bhindi, lauki, "
            "palak/spinach, tomatoes, green chillies, ginger, coconut, oats, milk, eggs, and sprouts. "
            f"Family members & dietary restrictions: {members_desc}. "
            "Strictly flag and exclude ANY ingredient matching any member's allergens[] in blocked_allergens[] "
            "and explain clearly in allergen_alert. "
            "Design ONE warm, practical shared Indian meal (shared_base_meal) built ONLY from the detected safe ingredients, "
            "with specific elder_adaptation (honoring conditions like Type 2 Diabetes / Hypertension / CKD) and child_adaptation."
        )
        return await self.analyze_multimodal_json(
            prompt=prompt,
            media_bytes=image_bytes,
            mime_type=mime_type,
            response_schema=schema,
            system_instruction="You are an Indian Family Nutrition & Allergen Safety Chef. Return strict JSON.",
        )

    async def classify_scam_intent(
        self,
        transcript: str,
        language: str = "auto",
    ) -> Optional[dict[str, Any]]:
        """Classify English/Telugu/Hindi/Tenglish scam calls via gemini-4-hydrogen."""
        if not (transcript or "").strip():
            return None
        schema = {
            "type": "OBJECT",
            "properties": {
                "social_engineering_score": {"type": "NUMBER"},
                "tactics": {"type": "ARRAY", "items": {"type": "STRING"}},
                "detected_language": {"type": "STRING"},
                "reason": {"type": "STRING"},
            },
        }
        prompt = (
            "You are KavachScam, protecting Indian senior citizens from phone fraud in English, Telugu, Hindi, and Tenglish/Hinglish. "
            "Detect police/CBI/customs 'digital arrest' threats, fake arrest/accident panic about family members, "
            "secrecy coercion, and urgent money/UPI/PhonePe/GPay/OTP/bank demands (e.g., dabbulu/డబ్బులు pampinchu/పంపించు ivvu, paise bhejo). "
            "Normal polite family greetings must score < 15. Clear scam coercion must score >= 85.\n"
            f"Language hint: {language}\n"
            f"Transcript: {transcript!r}"
        )
        return await self.analyze_multimodal_json(
            prompt=prompt,
            response_schema=schema,
            temperature=0.0,
        )

    async def verify_schemes_with_search(
        self,
        age: int,
        state: str,
        role: str,
        existing_scheme_names: list[str],
    ) -> Optional[dict[str, Any]]:
        """Use Google Search grounding on gemini-4-hydrogen to verify live Indian central & state schemes."""
        prompt = (
            f"Verify current 2025-2026 Indian central and {state} state government welfare, health, pension, "
            f"or scholarship schemes eligible for a {age}-year-old ({role}) residing in {state}, India. "
            f"We already matched: {', '.join(existing_scheme_names) or 'None'}. "
            "Provide a concise 3-bullet live verification note confirming current benefits, income/age criteria, "
            "and official portal URLs (such as beneficiary.nha.gov.in, scholarships.gov.in, or state portals)."
        )
        return await self.generate_text(
            prompt=prompt,
            system_instruction="Be concise, factual, and cite official Indian government portals only.",
            use_search_grounding=True,
            temperature=0.1,
        )

    async def route_smart_upload(
        self,
        file_bytes: bytes,
        mime_type: str,
        filename: str = "",
    ) -> Optional[dict[str, Any]]:
        """Classify an arbitrary family upload into prescription/discharge, hospital bill, or fridge photo."""
        schema = {
            "type": "OBJECT",
            "properties": {
                "category": {"type": "STRING"},
                "reason": {"type": "STRING"},
            },
        }
        prompt = (
            f"Inspect this uploaded file (filename={filename!r}, mime={mime_type}) and classify it into EXACTLY one category:\n"
            "- 'prescription': doctor prescription, pill strip photo, hospital discharge summary, or lab report\n"
            "- 'bill': hospital invoice, pharmacy receipt, or itemized medical bill\n"
            "- 'fridge': refrigerator photo, kitchen counter, vegetables, food, or pantry ingredients\n"
            "Return JSON with category and a short 1-sentence reason."
        )
        return await self.analyze_multimodal_json(
            prompt=prompt,
            media_bytes=file_bytes,
            mime_type=mime_type,
            response_schema=schema,
            temperature=0.0,
        )

    def embed_sync(self, texts: list[str]) -> Optional[list[np.ndarray]]:
        """Embed texts using Google `gemini-embedding-001` in batches <= 80 to respect API limits."""
        client = self._get_client(ignore_cooldown=True)
        if client is None or not texts:
            return None
        try:
            out: list[np.ndarray] = []
            batch_size = 80
            for start in range(0, len(texts), batch_size):
                batch = [(t[:4000] if (t or "").strip() else " ") for t in texts[start : start + batch_size]]
                resp = client.models.embed_content(
                    model=settings.gemini_embed_model,
                    contents=batch,
                )
                embeddings = getattr(resp, "embeddings", None) or []
                if len(embeddings) != len(batch):
                    return None
                for emb in embeddings:
                    vals = getattr(emb, "values", None) or []
                    arr = np.array(vals, dtype=np.float32)
                    norm = float(np.linalg.norm(arr))
                    out.append(arr / norm if norm > 1e-8 else arr)
            return out if len(out) == len(texts) else None
        except Exception as exc:
            logger.warning("Gemini embed_sync failed (%s): %s", type(exc).__name__, exc)
            return None


gemini_service = GeminiService()
