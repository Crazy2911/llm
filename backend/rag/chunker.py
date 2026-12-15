from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Optional


def structure_aware_chunk_pages(
    pages: list[dict[str, Any]],
    *,
    doc_name: str,
    family_id: str = "public",
    member_id: Optional[str] = None,
    state: str = "All India",
    effective_date: Optional[str] = None,
    corpus_type: str = "uploaded_document",
    max_chars: int = 680,
) -> list[dict[str, Any]]:
    """
    Structure-aware chunker that preserves:
      - Section headings (`# ...`, `ALL CAPS HEADINGS`, `Section ...:`)
      - Table rows & itemized bill lines without splitting mid-row
      - Prescription medication rows (`1. Tab. Frusenex 40mg...`)
    Attaches strict multi-tenant & provenance metadata to every chunk.
    """
    eff_date = (effective_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"))[:10]
    chunks: list[dict[str, Any]] = []
    heading_re = re.compile(
        r"^(?:#{1,3}\s+.+|(?:SECTION|GUIDELINE|RX|MEDICATIONS|DIAGNOSIS|SUMMARY|BILL|ITEMIZED|CIRCULAR|WARNING)[\s:–-].*|[A-Z][A-Z0-9\s/&()-]{4,48}:?)$"
    )

    for page_obj in pages:
        page_num = int(page_obj.get("page_number", 1) or 1)
        raw_text = str(page_obj.get("text") or "").strip()
        default_section = str(page_obj.get("section") or f"Page {page_num}").strip()
        if not raw_text:
            continue

        lines = [l.rstrip() for l in raw_text.splitlines() if l.strip()]
        current_section = default_section
        buf: list[str] = []
        buf_len = 0

        def _flush() -> None:
            nonlocal buf, buf_len
            if not buf:
                return
            body = "\n".join(buf).strip()
            if len(body) < 12:
                buf, buf_len = [], 0
                return
            idx = len(chunks)
            chunk_id = hashlib.md5(
                f"{family_id}|{doc_name}|{page_num}|{current_section}|{idx}|{body[:80]}".encode("utf-8")
            ).hexdigest()
            chunks.append(
                {
                    "chunk_id": chunk_id,
                    "text": body,
                    "family_id": family_id,
                    "member_id": member_id or "",
                    "state": state or "All India",
                    "doc_name": doc_name,
                    "page_number": page_num,
                    "section": current_section,
                    "effective_date": eff_date,
                    "corpus_type": corpus_type,
                }
            )
            buf, buf_len = [], 0

        for line in lines:
            stripped = line.strip()
            if heading_re.match(stripped) and len(stripped) <= 90 and not re.search(r"₹\s*\d|Rs\.?\s*\d", stripped):
                if buf_len >= 120:
                    _flush()
                current_section = stripped.lstrip("# ").rstrip(":")
                buf.append(stripped)
                buf_len += len(stripped) + 1
                continue

            # Keep table rows / numbered Rx items intact inside the current chunk until max_chars
            if buf_len + len(stripped) + 1 > max_chars and buf:
                _flush()
                buf.append(f"[{current_section}]")
                buf_len = len(current_section) + 3
            buf.append(stripped)
            buf_len += len(stripped) + 1

        _flush()

    return chunks
