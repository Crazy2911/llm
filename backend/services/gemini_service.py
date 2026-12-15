from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any, Optional

import numpy as np

from app.config import settings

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

    @property
    def is_configured(self) -> bool:
        return bool((settings.gemini_api_key or "").strip())

    def _in_cooldown(self) -> bool:
        return time.monotonic() < self._cooldown_until

    def _trip_cooldown_if_unavailable(self, exc: Exception) -> None:
        msg = str(exc)
        if "503" in msg or "UNAVAILABLE" in msg or "429" in msg or "RESOURCE_EXHAUSTED" in msg:
            self._cooldown_until = time.monotonic() + 45.0

    def _get_client(self):
        if not self.is_configured or self._in_cooldown():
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

        def _call() -> Optional[dict[str, Any]]:
            from google.genai import types

            parts: list[Any] = [prompt]
            if media_bytes and mime_type:
                parts.append(types.Part.from_bytes(data=media_bytes, mime_type=mime_type))

            cfg_kwargs: dict[str, Any] = {
                "temperature": temperature,
                "response_mime_type": "application/json",
            }
            if system_instruction:
                cfg_kwargs["system_instruction"] = system_instruction
            if response_schema:
                cfg_kwargs["response_schema"] = response_schema

            resp = client.models.generate_content(
                model=settings.gemini_model,
                contents=parts,
                config=types.GenerateContentConfig(**cfg_kwargs),
            )
            parsed = self._extract_json(getattr(resp, "text", "") or "")
            return parsed if isinstance(parsed, dict) else None

        try:
            return await asyncio.wait_for(asyncio.to_thread(_call), timeout=12.0)
        except Exception as exc:
            self._trip_cooldown_if_unavailable(exc)
            logger.warning("Gemini analyze_multimodal_json failed (%s): %s", type(exc).__name__, exc)
            return None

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
        """Embed texts using Google `gemini-embedding-001`."""
        client = self._get_client()
        if client is None or not texts:
            return None
        try:
            resp = client.models.embed_content(
                model=settings.gemini_embed_model,
                contents=[t[:4000] for t in texts],
            )
            embeddings = getattr(resp, "embeddings", None) or []
            out: list[np.ndarray] = []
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
