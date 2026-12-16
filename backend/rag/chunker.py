from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Optional

from rag.sanitizer import (
    humanize_doc_title,
    is_binary_or_garbage,
    resolve_namespace,
    sanitize_extracted_text,
)


def structure_aware_chunk_pages(
    pages: list[dict[str, Any]],
    *,
    doc_name: str,
    doc_id: Optional[str] = None,
    family_id: str = "public",
    member_id: Optional[str] = None,
    state: str = "All India",
    effective_date: Optional[str] = None,
    corpus_type: str = "uploaded_document",
    namespace: Optional[str] = None,
    max_chars: int = 680,
) -> list[dict[str, Any]]:
    """
    Structure-aware chunker that:
      - Sanitizes & rejects binary/C2PA garbage text before chunking
      - Preserves section headings, table rows & prescription rows
      - Tags every chunk with strict multi-tenant, doc_id, and namespace metadata
    """
    eff_date = (effective_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"))[:10]
    clean_doc_name = humanize_doc_title(doc_name)
    resolved_ns = namespace or resolve_namespace(corpus_type)
    resolved_doc_id = doc_id or f"doc_{hashlib.md5(f'{family_id}|{doc_name}'.encode('utf-8')).hexdigest()[:10]}"
    chunks: list[dict[str, Any]] = []
    heading_re = re.compile(
        r"^(?:#{1,3}\s+.+|(?:SECTION|GUIDELINE|RX|MEDICATIONS|DIAGNOSIS|SUMMARY|BILL|ITEMIZED|CIRCULAR|WARNING)[\s:–-].*|[A-Z][A-Z0-9\s/&()-]{4,48}:?)$"
    )

    for page_obj in pages:
        page_num = int(page_obj.get("page_number", 1) or 1)
        raw_text = sanitize_extracted_text(str(page_obj.get("text") or ""))
        default_section = str(page_obj.get("section") or f"Page {page_num}").strip()
        if not raw_text or is_binary_or_garbage(raw_text):
            continue

        lines = [l.rstrip() for l in raw_text.splitlines() if l.strip()]
        current_section = default_section
        buf: list[str] = []
        buf_len = 0

        def _flush() -> None:
            nonlocal buf, buf_len
            if not buf:
                return
            body = sanitize_extracted_text("\n".join(buf))
            if len(body) < 12 or is_binary_or_garbage(body):
                buf, buf_len = [], 0
                return
            idx = len(chunks)
            chunk_id = hashlib.md5(
                f"{family_id}|{resolved_doc_id}|{page_num}|{current_section}|{idx}|{body[:80]}".encode("utf-8")
            ).hexdigest()
            chunks.append(
                {
                    "chunk_id": chunk_id,
                    "doc_id": resolved_doc_id,
                    "text": body,
                    "family_id": family_id,
                    "member_id": member_id or "",
                    "state": state or "All India",
                    "doc_name": clean_doc_name,
                    "page_number": page_num,
                    "section": current_section,
                    "effective_date": eff_date,
                    "corpus_type": corpus_type,
                    "namespace": resolved_ns,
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

            if buf_len + len(stripped) + 1 > max_chars and buf:
                _flush()
                buf.append(f"[{current_section}]")
                buf_len = len(current_section) + 3
            buf.append(stripped)
            buf_len += len(stripped) + 1

        _flush()

    return chunks
