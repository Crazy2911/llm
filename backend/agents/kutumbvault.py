from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Optional

from db.sqlite_store import sqlite_store
from rag.engine import rag_engine
from rag.ingestion import ingest_document_zero_pii
from services.gemini_service import gemini_service


class KutumbVaultAgent:
    """Module 7: Family Insurance, Legal & Nominee Vault RAG + 30-Day Renewal & Missing-Nominee Radar."""

    async def upload_vault_document(
        self,
        *,
        file_bytes: Optional[bytes] = None,
        raw_text: str = "",
        filename: str = "family_policy.pdf",
        category: str = "Health Insurance",
        family_id: str = "demo_kanuru_family",
    ) -> dict[str, Any]:
        ingested = await ingest_document_zero_pii(
            file_bytes=file_bytes,
            raw_text=raw_text or None,
            filename=filename,
            family_id=family_id,
            corpus_type="vault",
        )
        preview = ingested["redacted_text_preview"]

        # Structured extraction via Gemini 4 Hydrogen -> regex fallback
        schema = {
            "type": "OBJECT",
            "properties": {
                "category": {"type": "STRING"},
                "title": {"type": "STRING"},
                "provider": {"type": "STRING"},
                "policy_number": {"type": "STRING"},
                "expiry_date": {"type": "STRING"},
                "nominee": {"type": "STRING"},
                "coverage_inr": {"type": "INTEGER"},
                "summary": {"type": "STRING"},
            },
        }
        gem = await gemini_service.analyze_multimodal_json(
            prompt=(
                f"Extract structured metadata from this PII-scrubbed Indian family vault document (category hint={category}):\n"
                f"{preview[:3000]}\n"
                "Return JSON: category, title, provider, policy_number, expiry_date (YYYY-MM-DD or ''), "
                "nominee (name or '' if missing), coverage_inr (integer), summary."
            ),
            response_schema=schema,
            temperature=0.0,
        )

        # Regex fallbacks if Gemini key not set
        exp_m = re.search(r"(?:expir\w*|valid\s*(?:upto|till|until)|renewal)[^0-9]{0,20}(20\d{2}-\d{2}-\d{2})", preview, re.I)
        pol_m = re.search(r"(?:policy|rc|account)\s*(?:no\.?|number|id)?[:\s#-]+([A-Z0-9-]{5,24})", preview, re.I)
        nom_m = re.search(r"nominee[:\s-]+([A-Za-z\[\]_0-9\s]{3,40})", preview, re.I)
        cov_m = re.search(r"(?:sum\s*insured|cover\w*)[^0-9]{0,18}(?:₹|Rs\.?\s*)?([\d,]{5,12})", preview, re.I)

        nominee_val = str((gem or {}).get("nominee") or (nom_m.group(1).strip() if nom_m else "")).strip()
        if nominee_val.lower() in ("none", "missing", "nil", "n/a", "not specified"):
            nominee_val = ""

        item = sqlite_store.add_vault_item(
            family_id,
            {
                "category": (gem or {}).get("category") or category,
                "title": (gem or {}).get("title") or filename.rsplit(".", 1)[0].replace("_", " "),
                "provider": (gem or {}).get("provider") or "Verified Provider",
                "policy_number": (gem or {}).get("policy_number") or (pol_m.group(1) if pol_m else ""),
                "expiry_date": str((gem or {}).get("expiry_date") or (exp_m.group(1) if exp_m else ""))[:10],
                "nominee": nominee_val,
                "coverage_inr": int((gem or {}).get("coverage_inr") or (int(cov_m.group(1).replace(",", "")) if cov_m else 0)),
                "doc_name": filename,
                "summary": (gem or {}).get("summary") or preview[:260],
            },
        )
        sqlite_store.record_document(
            family_id=family_id,
            member_id="",
            doc_name=filename,
            corpus_type="vault",
            pii_scrubbed=ingested["pii_scrubbed"],
            chunks_count=ingested["chunks_indexed"],
            effective_date=item.get("expiry_date", ""),
        )
        return {
            "item": item,
            "pii_scrubbed": ingested["pii_scrubbed"],
            "chunks_indexed": ingested["chunks_indexed"],
        }

    async def query_vault(self, *, family_id: str, question: str) -> dict[str, Any]:
        # Strictly isolate to family vault docs + IRDAI billing/insurance circulars (never welfare schemes!)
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
