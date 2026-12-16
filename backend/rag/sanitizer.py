from __future__ import annotations

import re

_BINARY_NOISE_PATTERNS = (
    "jumbf=",
    "/c2pa/",
    "c2pa.",
    "c2pa.assertions",
    "c2pa.hash",
    "\x89png",
    "%pdf-",
    "ihdr",
    "idat",
    "iend",
    "adobe xmp",
)

_SLUG_LABELS: dict[str, str] = {
    "rahul_call_time": "Rahul's call time",
    "family_call_time": "Family call time",
    "where_am_i": "Home & location reassurance",
    "daily_routine": "Daily routine check",
    "grandchild_memory": "Grandchild memories",
    "memory_anchor": "Memory reassurance",
    "elder_fall": "Elder fall check",
    "chest_pain": "Chest discomfort triage",
    "hypoglycemia": "Low blood sugar check",
    "child_allergy": "Child allergy check",
}

NAMESPACE_MAP: dict[str, str] = {
    "uploaded_document": "uploaded_docs",
    "prescription": "uploaded_docs",
    "lab_report": "uploaded_docs",
    "hospital_bill": "uploaded_docs",
    "vault": "uploaded_docs",
    "policy_vault": "uploaded_docs",
    "insurance_vault": "uploaded_docs",
    "family_profile": "uploaded_docs",
    "medical_drugs": "icmr_guidelines",
    "drug_monograph": "icmr_guidelines",
    "nutrition_icmr": "icmr_guidelines",
    "nutrition_guideline": "icmr_guidelines",
    "lab_references": "icmr_guidelines",
    "first_aid": "icmr_guidelines",
    "dementia_care": "icmr_guidelines",
    "billing_rates": "irdai_circulars",
    "govt_schemes": "welfare_schemes",
    "welfare_scheme": "welfare_schemes",
    "cybercrime_advisories": "welfare_schemes",
    "cybercrime_advisory": "welfare_schemes",
    "education": "textbook_kb",
    "education_sample": "textbook_kb",
    "memory_vault": "memory_vault",
}


def resolve_namespace(corpus_type: str) -> str:
    return NAMESPACE_MAP.get((corpus_type or "").strip().lower(), "uploaded_docs")


def is_binary_or_garbage(text: str) -> bool:
    """Reject raw PNG/PDF binary headers, C2PA/JUMBF assertions, or high control-char gibberish."""
    if not text or not text.strip():
        return True
    low = text.lower()
    if any(tok in low for tok in _BINARY_NOISE_PATTERNS):
        return True

    total = len(text)
    ctrl = sum(1 for ch in text if ord(ch) < 32 and ch not in ("\n", "\r", "\t"))
    if ctrl / max(1, total) > 0.04:
        return True

    # Reject text dominated by replacement char  or binary symbol noise
    repl = text.count("\ufffd")
    if repl > 2 and repl / max(1, total) > 0.02:
        return True

    alnum = sum(1 for ch in text if ch.isalnum() or ch.isspace() or "\u0900" <= ch <= "\u0c7f")
    if total >= 24 and (alnum / total) < 0.45:
        return True
    return False


def sanitize_extracted_text(text: str) -> str:
    """Strip non-printable control characters and drop any binary/C2PA garbage lines."""
    if not text:
        return ""
    cleaned_chars = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffd]+", " ", text)
    kept_lines: list[str] = []
    for line in cleaned_chars.splitlines():
        s = re.sub(r"\s+", " ", line).strip()
        if not s:
            continue
        if is_binary_or_garbage(s):
            continue
        kept_lines.append(s)
    return "\n".join(kept_lines).strip()


def humanize_doc_title(raw_name: str) -> str:
    """Convert raw UUID-prefixed filenames or doc IDs into clean readable titles."""
    val = (raw_name or "").strip()
    if not val:
        return "Uploaded Document"
    # Strip raw leading hex UUID prefixes (e.g. '9f8a7b6c-1234_lab_report.pdf' or 'doc_9a8b7c6d')
    val = re.sub(r"^(?:[0-9a-f]{8}(?:-[0-9a-f]{4,}){1,4}|[0-9a-f]{6,32})[_-]+", "", val, flags=re.I)
    if re.fullmatch(r"(?:doc_)?[0-9a-f-]{8,}", val, flags=re.I):
        return "Uploaded Document"
    # Strip file extension for clean display if it looks like a raw filename
    if re.search(r"\.(?:pdf|png|jpe?g|webp|txt)$", val, re.I):
        stem = re.sub(r"\.(?:pdf|png|jpe?g|webp|txt)$", "", val, flags=re.I)
        stem = re.sub(r"[_-]+", " ", stem).strip()
        return stem.title() if stem else val
    return val


def humanize_slug(slug: str) -> str:
    s = (slug or "").strip()
    if not s:
        return "General"
    low = s.lower()
    if low in _SLUG_LABELS:
        return _SLUG_LABELS[low]
    return re.sub(r"[_-]+", " ", s).strip().title()


def trim_snippet_cleanly(text: str, max_chars: int = 440) -> str:
    """Trim snippet cleanly at a sentence or whole-word boundary without chopping mid-word."""
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if len(clean) <= max_chars:
        return clean
    window = clean[:max_chars]
    # Try sentence boundary first
    sent_end = max(window.rfind(". "), window.rfind("! "), window.rfind("? "))
    if sent_end >= int(max_chars * 0.45):
        return window[: sent_end + 1].strip()
    word_end = window.rfind(" ")
    if word_end >= int(max_chars * 0.4):
        return window[:word_end].rstrip(",;:") + "..."
    return window.rstrip() + "..."
