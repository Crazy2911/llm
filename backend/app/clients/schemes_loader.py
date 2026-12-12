from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.config import DATA_DIR


SCHEMES_DIR = DATA_DIR / "schemes"


def load_scheme_documents() -> list[dict[str, Any]]:
    """Load curated government scheme markdown documents for SarkariHaq RAG matching."""
    docs: list[dict[str, Any]] = []
    if not SCHEMES_DIR.exists():
        return docs

    for md_path in sorted(SCHEMES_DIR.glob("*.md")):
        raw = md_path.read_text(encoding="utf-8")
        title_match = re.search(r"^#\s+(.+)$", raw, re.MULTILINE)
        title = title_match.group(1).strip() if title_match else md_path.stem

        def _field(name: str, default: str = "") -> str:
            m = re.search(rf"\*\*{re.escape(name)}:\*\*\s*(.+)", raw)
            return m.group(1).strip().strip("`") if m else default

        checklist = re.findall(r"^\s*\d+\.\s+(.+)$", raw, re.MULTILINE)
        min_age_str = _field("Min Age", "0")
        max_age_str = _field("Max Age", "120")
        try:
            min_age = int(re.findall(r"\d+", min_age_str)[0])
        except Exception:
            min_age = 0
        try:
            max_age = int(re.findall(r"\d+", max_age_str)[0])
        except Exception:
            max_age = 120

        docs.append(
            {
                "id": _field("Scheme ID", f"scheme_{md_path.stem}"),
                "title": title,
                "authority": _field("Authority", "Government of India"),
                "official_url": _field("Official URL", "https://www.india.gov.in"),
                "target_group": _field("Target Group", "Grandparent"),
                "min_age": min_age,
                "max_age": max_age,
                "income_cap": _field("Income Cap", "See portal"),
                "benefit": _field("Benefit", ""),
                "eligibility_rule": _field("Eligibility Rule", ""),
                "required_documents": [
                    d.strip() for d in _field("Required Documents", "").split(",") if d.strip()
                ],
                "checklist": checklist,
                "raw_markdown": raw,
                "source_file": md_path.name,
            }
        )
    return docs
