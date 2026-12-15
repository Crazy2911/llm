from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx

from app.config import DATA_DIR, settings


_CACHE_PATH = DATA_DIR / "cached" / "openfda_cache.json"


def _load_cache() -> dict[str, Any]:
    if _CACHE_PATH.exists():
        return json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
    return {}


def _clean_clinical_snippet(text: str, max_len: int = 320, filter_pregnancy: bool = True) -> str:
    """Truncate cleanly at a sentence boundary and filter irrelevant pregnancy/fetal-toxicity warnings for 72yo seniors."""
    import re

    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return ""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
    if filter_pregnancy:
        filtered = [
            s for s in sentences
            if not any(k in s.lower() for k in ("fetal toxicity", "pregnancy", "pregnant", "fetus", "embryo", "lactation", "breastfeeding"))
        ]
        if filtered:
            sentences = filtered
        elif any(k in cleaned.lower() for k in ("fetal toxicity", "pregnancy", "fetus")):
            return ""
    out: list[str] = []
    cur_len = 0
    for s in sentences:
        if cur_len + len(s) + (1 if out else 0) <= max_len:
            out.append(s)
            cur_len += len(s) + (1 if out else 0)
        elif not out:
            # First sentence alone exceeds max_len — cut cleanly at last space before max_len
            cut = s[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;:")
            return cut + "."
        else:
            break
    return " ".join(out)


async def lookup_drug_label(generic_salt: str) -> tuple[dict[str, Any], str]:
    """
    Query live openFDA Drug Label API (`https://api.fda.gov/drug/label.json`) with
    deterministic local cached fallback. Returns (label_info, source_badge).
    """
    key = generic_salt.strip().lower()
    cache = _load_cache()

    url = "https://api.fda.gov/drug/label.json"
    params = {"search": f'openfda.generic_name:"{key}"', "limit": 1}
    try:
        async def _poll():
            async with httpx.AsyncClient(timeout=settings.external_api_timeout_sec) as client:
                return await client.get(url, params=params)

        resp = await asyncio.wait_for(_poll(), timeout=min(float(settings.external_api_timeout_sec), 3.5))
        if resp.status_code == 200:
            data = resp.json()
            results = data.get("results", [])
            if results:
                r = results[0]
                openfda = r.get("openfda", {})
                boxed = _clean_clinical_snippet((r.get("boxed_warning") or [""])[0])
                warns = _clean_clinical_snippet((r.get("warnings") or r.get("warnings_and_cautions") or [""])[0])
                inter = _clean_clinical_snippet((r.get("drug_interactions") or [""])[0])
                return (
                    {
                        "generic_name": (openfda.get("generic_name") or [generic_salt.upper()])[0],
                        "brand_names": openfda.get("brand_name", [])[:5],
                        "pharmacologic_class": (openfda.get("pharm_class_epc") or ["Prescription Drug"])[0],
                        "boxed_warning": boxed,
                        "warnings": warns or "Monitor blood pressure, electrolytes, and renal function closely with prescribing physician.",
                        "drug_interactions": inter,
                    },
                    "openFDA Live API",
                )
    except Exception:
        pass

    if key in cache:
        c = dict(cache[key])
        c["boxed_warning"] = _clean_clinical_snippet(c.get("boxed_warning", ""))
        c["warnings"] = _clean_clinical_snippet(c.get("warnings", "")) or c.get("warnings", "")
        return c, "openFDA (cached)"

    return (
        {
            "generic_name": generic_salt.upper(),
            "brand_names": [],
            "pharmacologic_class": "Clinical Medication",
            "boxed_warning": "",
            "warnings": "Follow prescribing clinician dosage instructions carefully.",
            "drug_interactions": "Verify all co-medications with physician.",
        },
        "openFDA (local-fallback)",
    )
