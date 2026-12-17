from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Optional

from app.events import event_bus
from app.providers.factory import providers
from app.schemas import Severity
from db.sqlite_store import sqlite_store
from rag.engine import rag_engine
from rag.ingestion import ingest_document_zero_pii
from rag.sanitizer import humanize_doc_title, sanitize_extracted_text
from services.gemini_service import gemini_service


def _extract_policy_header_title(unmasked_text: str, filename: str) -> str:
    """Scan top header lines for an actual Indian insurance/policy product title before falling back to filename."""
    policy_kws = (
        "star health", "red carpet", "senior citizen", "hdfc ergo", "icici lombard", "niva bupa",
        "care health", "bajaj allianz", "new india assurance", "united india", "oriental insurance",
        "lic", "mediclaim", "health insurance", "term life", "policy", "certificate", "arogya",
    )
    for ln in (unmasked_text or "").splitlines()[:10]:
        s = re.sub(r"\s+", " ", ln).strip(" :-|#*")
        if len(s) < 8 or len(s) > 120:
            continue
        low = s.lower()
        if low.startswith(("policy no", "policy number", "nominee", "patient", "date", "expiry", "valid")):
            continue
        if any(k in low for k in policy_kws):
            return s
    return humanize_doc_title(filename)


_MISSING_NOMINEE_RE = re.compile(
    r"^(?:none|missing|nil|null|n/?a|na|blank|pending|empty|unassigned|unknown|[-–—._\s]+|"
    r"not\s+(?:specified|registered|added|mentioned|listed|provided|available|applicable|assigned|updated|found|given).*|"
    r"no\s+nominee.*|to\s+be\s+(?:updated|added|registered|specified).*|please\s+(?:update|add).*|action\s+needed.*)$",
    re.I,
)


def _normalize_nominee_value(raw_val: str) -> str:
    val = re.sub(r"\s+", " ", (raw_val or "")).strip(" ,.:;-–—")
    if not val or len(val) < 2 or _MISSING_NOMINEE_RE.match(val):
        return ""
    return val[:80]


def _extract_nominee_clean(unmasked_text: str) -> str:
    m = re.search(
        r"\bNominee(?:\s*Details|\s*Name)?\s*[:\-]\s*([^\n|;]+)",
        unmasked_text or "",
        re.I,
    )
    if not m:
        return ""
    return _normalize_nominee_value(m.group(1))


def _extract_provider_clean(unmasked_text: str, title: str) -> str:
    combined = f"{title}\n{unmasked_text[:600]}"
    for brand in (
        "Star Health",
        "HDFC Ergo",
        "ICICI Lombard",
        "Niva Bupa",
        "Care Health",
        "Bajaj Allianz",
        "New India Assurance",
        "Oriental Insurance",
        "United India Insurance",
        "LIC of India",
        "SBI General",
    ):
        if brand.lower() in combined.lower():
            return brand
    return "Verified Insurer"


_SALT_TO_DISEASE_MAP: dict[str, tuple[str, ...]] = {
    "furosemide": ("hypertension", "heart failure", "edema", "cardiac", "renal", "kidney"),
    "telmisartan": ("hypertension", "blood pressure", "cardiac", "kidney"),
    "amlodipine": ("hypertension", "blood pressure", "angina", "cardiac"),
    "metformin": ("diabetes", "type 2 diabetes", "t2dm", "glycemic", "sugar"),
    "atorvastatin": ("cholesterol", "dyslipidemia", "cardiac", "coronary"),
    "rosuvastatin": ("cholesterol", "dyslipidemia", "cardiac"),
    "aspirin": ("cardiac", "coronary", "cad", "stroke"),
    "clopidogrel": ("cardiac", "coronary", "cad", "stroke"),
    "salbutamol": ("asthma", "copd", "respiratory", "bronchitis"),
    "budesonide": ("asthma", "copd", "respiratory"),
    "levothyroxine": ("hypothyroidism", "thyroid"),
}


class KutumbVaultAgent:
    """Module 7: Family Insurance, Legal & Nominee Vault RAG + 30-Day Renewal, Missing-Nominee Radar & Bill Coverage."""

    async def upload_vault_document(
        self,
        *,
        file_bytes: Optional[bytes] = None,
        raw_text: str = "",
        filename: str = "family_policy.pdf",
        category: str = "Health Insurance",
        family_id: str = "demo_kanuru_family",
    ) -> dict[str, Any]:
        unmasked_text = raw_text.strip()
        if not unmasked_text and file_bytes:
            unmasked_text = sanitize_extracted_text(await providers.ocr.extract_text(file_bytes, filename))

        low_fn = filename.lower()
        is_img = low_fn.endswith((".png", ".jpg", ".jpeg", ".webp")) or (
            bool(file_bytes) and file_bytes.startswith((b"\x89PNG", b"\xff\xd8\xff"))
        )
        mime = (
            "image/png"
            if (low_fn.endswith(".png") or (file_bytes and file_bytes.startswith(b"\x89PNG")))
            else ("image/jpeg" if is_img else "application/pdf")
        )

        # Structured Vision/LLM extraction BEFORE masking (keeps full policy header & nominee relation intact in vault table)
        gem = await gemini_service.extract_policy_document(
            file_bytes=file_bytes,
            mime_type=mime,
            text_hint=unmasked_text[:2800],
        )

        # If PDF/OCR was blank and Gemini returned text/summary via OCR vision, extract text hint for deterministic fallback
        if not unmasked_text and is_img and file_bytes:
            vis_txt = await gemini_service.ocr_image_vision(file_bytes, mime_type=mime)
            if vis_txt:
                unmasked_text = sanitize_extracted_text(vis_txt)

        # Zero-PII ingestion into Qdrant Vector DB
        ingested = await ingest_document_zero_pii(
            file_bytes=file_bytes,
            raw_text=unmasked_text or None,
            filename=filename,
            family_id=family_id,
            corpus_type="vault",
        )
        preview = ingested["redacted_text_preview"]
        combined_text = unmasked_text or preview

        exp_m = re.search(
            r"(?:expir\w*|valid\s*(?:upto|till|until)|renewal)[^0-9]{0,24}(20\d{2}-\d{2}-\d{2})",
            combined_text,
            re.I,
        )
        pol_m = re.search(
            r"(?:policy|rc|account)\s*(?:no\.?|number|id)?[:\s#-]+([A-Z0-9/-]{5,28})",
            combined_text,
            re.I,
        )
        cov_m = re.search(
            r"(?:sum\s*insured|cover(?:age)?(?:\s*limit)?)[^0-9]{0,20}(?:₹|Rs\.?|INR\s*)?([\d,]{5,12})",
            combined_text,
            re.I,
        )
        lakh_m = re.search(
            r"(?:sum\s*insured|cover(?:age)?(?:\s*limit)?)[^0-9]{0,20}(?:₹|Rs\.?\s*)?(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac)\b",
            combined_text,
            re.I,
        )

        gem_title = (gem.title.strip() if gem and gem.title else "")
        resolved_title = (
            gem_title
            if (gem_title and "gemini generated" not in gem_title.lower() and not gem_title.lower().startswith("img"))
            else _extract_policy_header_title(combined_text, filename)
        )
        nominee_val = _normalize_nominee_value(gem.nominee if gem and gem.nominee else "") or _extract_nominee_clean(
            combined_text
        )

        cov_inr = (
            int(gem.coverage_inr)
            if (gem and gem.coverage_inr > 0)
            else (
                int(cov_m.group(1).replace(",", ""))
                if cov_m
                else (int(float(lakh_m.group(1)) * 100000) if lakh_m else 0)
            )
        )
        provider_val = (gem.provider.strip() if gem and gem.provider else "") or _extract_provider_clean(
            combined_text, resolved_title
        )
        covered_conds = (gem.covered_conditions if gem and gem.covered_conditions else [])
        cond_note = f" Covers: {', '.join(covered_conds[:5])}." if covered_conds else ""

        item = sqlite_store.add_vault_item(
            family_id,
            {
                "category": (gem.category.strip() if gem and gem.category else category) or category,
                "title": resolved_title,
                "provider": provider_val,
                "policy_number": (gem.policy_number.strip() if gem and gem.policy_number else "")
                or (pol_m.group(1).strip() if pol_m else ""),
                "expiry_date": str(
                    (gem.expiry_date.strip() if gem and gem.expiry_date else "")
                    or (exp_m.group(1) if exp_m else "")
                )[:10],
                "nominee": nominee_val,
                "coverage_inr": cov_inr,
                "doc_name": resolved_title or filename,
                "summary": ((gem.summary.strip() if gem and gem.summary else "") or preview[:220]) + cond_note,
            },
        )
        sqlite_store.record_document(
            family_id=family_id,
            member_id="",
            doc_name=resolved_title or filename,
            corpus_type="vault",
            pii_scrubbed=ingested["pii_scrubbed"],
            chunks_count=ingested["chunks_indexed"],
            effective_date=item.get("expiry_date", ""),
        )
        await event_bus.publish(
            agent_name="KutumbVault",
            tool_used="MaskVault ➔ KutumbVault Policy Radar",
            detail=(
                f"Indexed policy '{item['title']}' (Cover ₹{item['coverage_inr']:,}, "
                f"Nominee: {item['nominee'] or 'MISSING'})."
            ),
            severity=Severity.AMBER if not item["nominee"] else Severity.GREEN,
            family_id=family_id,
            target_agent="BillAudit",
            model_tier="vision:gemini-3.5-flash-lite",
        )
        return {
            "item": item,
            "pii_scrubbed": ingested["pii_scrubbed"],
            "chunks_indexed": ingested["chunks_indexed"],
        }

    def match_policy_for_bill(
        self,
        *,
        family_id: str,
        bill_text: str,
        member_conditions: Optional[list[str]] = None,
        active_meds: Optional[list[dict[str, Any]]] = None,
    ) -> Optional[dict[str, Any]]:
        """
        Cross-Agent Insurance Matcher: finds the active health policy in KutumbVault,
        checks treatment/disease alignment STRICTLY against the bill + member's active medications/conditions,
        and returns coverage limit & plain-English summary.
        """
        items = sqlite_store.list_vault_items(family_id)
        if not items:
            return None

        health_items = [
            it for it in items
            if any(k in f"{it.get('category', '')} {it.get('title', '')}".lower() for k in ("health", "mediclaim", "medical", "arogya", "red carpet"))
        ] or items
        policy = health_items[0]

        meds = active_meds if active_meds is not None else sqlite_store.list_medications(family_id)
        pill_diseases: set[str] = set()
        for m in meds:
            salt_low = str(m.get("generic_salt") or "").lower()
            for salt_key, conds in _SALT_TO_DISEASE_MAP.items():
                if salt_key in salt_low:
                    pill_diseases.update(conds)
        for mc in member_conditions or []:
            if str(mc).strip():
                pill_diseases.add(str(mc).strip().lower())

        policy_blob = f"{policy.get('title', '')} {policy.get('summary', '')}".lower()
        bill_low = (bill_text or "").lower()
        matched_conditions: list[str] = []

        candidate_diseases = sorted(
            pill_diseases
            | {
                d
                for d in ("hypertension", "type 2 diabetes", "diabetes", "cardiac", "cataract", "asthma", "renal", "kidney", "icu", "hospitalization", "stroke")
                if d in bill_low or d in pill_diseases
            }
        )
        for d in candidate_diseases:
            # Keep strictly diseases matching our active pills/conditions OR explicitly in the bill/policy
            in_pills_or_member = any(d in pd or pd in d for pd in pill_diseases)
            in_bill = d in bill_low
            in_policy = d in policy_blob or "senior" in policy_blob or "hospitalization" in policy_blob or "red carpet" in policy_blob
            if (in_pills_or_member or in_bill) and in_policy:
                label = d.title() if d != "t2dm" else "Type 2 Diabetes"
                if label not in matched_conditions:
                    matched_conditions.append(label)

        cov_inr = int(policy.get("coverage_inr") or 0)
        cov_txt = f"up to ₹{cov_inr:,}" if cov_inr > 0 else "subject to policy sum insured"
        cond_txt = f" | Matched active conditions: {', '.join(matched_conditions[:4])}" if matched_conditions else ""
        return {
            "policy_title": policy.get("title", "Family Health Policy"),
            "provider": policy.get("provider", ""),
            "policy_number": policy.get("policy_number", ""),
            "coverage_inr": cov_inr,
            "nominee": policy.get("nominee", ""),
            "matched_conditions": matched_conditions[:5],
            "coverage_summary": f"Covered under {policy.get('title', 'Family Health Policy')} {cov_txt}{cond_txt}.",
        }

    async def query_vault(self, *, family_id: str, question: str) -> dict[str, Any]:
        rag_res = await rag_engine.query(
            question,
            family_id=family_id,
            corpus_types=["vault", "policy_vault", "billing_rates"],
            namespaces=["uploaded_docs", "irdai_circulars"],
        )
        return rag_res.model_dump()

    def get_expiries_and_radar(self, *, family_id: str) -> dict[str, Any]:
        items = sqlite_store.list_vault_items(family_id)
        today = datetime.now(timezone.utc).date()
        expiring_soon: list[dict[str, Any]] = []
        missing_nominees: list[dict[str, Any]] = []

        for it in items:
            exp_str = str(it.get("expiry_date") or "").strip()
            days_left: Optional[int] = None
            if re.match(r"^\d{4}-\d{2}-\d{2}$", exp_str):
                try:
                    dt = datetime.strptime(exp_str, "%Y-%m-%d").date()
                    days_left = (dt - today).days
                    if days_left <= 30:
                        expiring_soon.append({**it, "days_left": days_left})
                except Exception:
                    pass
            if not str(it.get("nominee") or "").strip():
                missing_nominees.append(it)

        return {
            "family_id": family_id,
            "items": items,
            "expiring_within_30_days": expiring_soon,
            "missing_nominee_alerts": missing_nominees,
        }


kutumbvault_agent = KutumbVaultAgent()
