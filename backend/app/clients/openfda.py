from __future__ import annotations

import json
from typing import Any

import httpx

from app.config import DATA_DIR, settings


_CACHE_PATH = DATA_DIR / "cached" / "openfda_cache.json"


def _load_cache() -> dict[str, Any]:
    if _CACHE_PATH.exists():
        return json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
    return {}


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
        async with httpx.AsyncClient(timeout=settings.external_api_timeout_sec) as client:
            resp = await client.get(url, params=params)
            if resp.status_code == 200:
                data = resp.json()
                results = data.get("results", [])
                if results:
                    r = results[0]
                    openfda = r.get("openfda", {})
                    return (
                        {
                            "generic_name": (openfda.get("generic_name") or [generic_salt.upper()])[0],
                            "brand_names": openfda.get("brand_name", [])[:5],
                            "pharmacologic_class": (openfda.get("pharm_class_epc") or ["Prescription Drug"])[0],
                            "boxed_warning": (r.get("boxed_warning") or [""])[0][:320],
                            "warnings": (r.get("warnings") or r.get("warnings_and_cautions") or [""])[0][:320],
                            "drug_interactions": (r.get("drug_interactions") or [""])[0][:320],
                        },
                        "openFDA Live API",
                    )
    except Exception:
        pass

    if key in cache:
        return cache[key], "openFDA (cached)"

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
