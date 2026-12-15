from __future__ import annotations

import asyncio
import io
import logging
import re
import time
from typing import Any, Optional

from PIL import Image

from app.agents.maskvault import maskvault_agent
from rag.chunker import structure_aware_chunk_pages
from services.ocr_redaction_service import local_ocr_service

logger = logging.getLogger(__name__)


def _extract_pdf_pages_sync(pdf_bytes: bytes) -> tuple[list[dict[str, Any]], str]:
    """Extract page-preserving text from PDF using pdfplumber with pypdf fallback."""
    pages: list[dict[str, Any]] = []
    # 1. pdfplumber preserves tables & layout best
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for idx, page in enumerate(pdf.pages, start=1):
                txt = (page.extract_text() or "").strip()
                tables = page.extract_tables() or []
                table_lines: list[str] = []
                for tbl in tables:
                    for row in tbl:
                        cleaned = [str(c or "").strip().replace("\n", " ") for c in row if str(c or "").strip()]
                        if cleaned:
                            table_lines.append(" | ".join(cleaned))
                combined = txt
                if table_lines and len("\n".join(table_lines)) > len(txt) * 0.4:
                    combined = f"{txt}\n" + "\n".join(table_lines) if txt else "\n".join(table_lines)
                if combined.strip():
                    pages.append({"page_number": idx, "text": combined.strip(), "section": f"Page {idx}"})
        if pages:
            return pages, "pdfplumber (layout + table parser)"
    except Exception as exc:
        logger.warning("pdfplumber failed (%s), falling back to pypdf", exc)

    # 2. pypdf fallback
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(pdf_bytes))
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                pages.append({"page_number": idx, "text": txt, "section": f"Page {idx}"})
        if pages:
            return pages, "pypdf text extractor"
    except Exception as exc:
        logger.warning("pypdf failed (%s)", exc)

    # 3. Raw UTF-8 text fallback (e.g. text-only upload)
    try:
        raw_txt = pdf_bytes.decode("utf-8", errors="ignore").strip()
        if raw_txt:
            return [{"page_number": 1, "text": raw_txt, "section": "Document"}], "UTF-8 text parser"
    except Exception:
        pass
    return [], "empty"


def _extract_image_text_sync(image_bytes: bytes) -> tuple[list[dict[str, Any]], str]:
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        txt = local_ocr_service.extract_full_text(img)
        if txt:
            return [{"page_number": 1, "text": txt, "section": "Scanned Image"}], "pytesseract OCR"
    except Exception as exc:
        logger.warning("Image OCR extraction failed (%s)", exc)
    return [], "image-no-text"


async def ingest_document_zero_pii(
    *,
    file_bytes: Optional[bytes] = None,
    raw_text: Optional[str] = None,
    filename: str = "uploaded_document.pdf",
    family_id: str = "demo_kanuru_family",
    member_id: Optional[str] = None,
    state: str = "All India",
    corpus_type: str = "uploaded_document",
    effective_date: Optional[str] = None,
) -> dict[str, Any]:
    """
    MaskVault 2.0 Zero-PII Ingestion Pipeline:
      1. Parse PDF / Image / Text off-thread via asyncio.to_thread()
      2. Scrub PII with Microsoft Presidio BEFORE chunking & embedding (raw PII never enters Qdrant!)
      3. Produce tight-bbox redacted PNG preview when image uploaded
      4. Structure-aware chunking with strict {family_id, member_id, state, doc_name, page_number, section, effective_date, corpus_type}
      5. Index chunks into Qdrant + BM25 Hybrid Store
    """
    from rag.engine import rag_engine

    t0 = time.perf_counter()
    stages: list[dict[str, Any]] = []

    low_fn = (filename or "doc.txt").lower()
    is_image = low_fn.endswith((".png", ".jpg", ".jpeg", ".webp"))
    is_pdf = low_fn.endswith(".pdf")

    # Stage 1: Parse
    s1_t = time.perf_counter()
    pages: list[dict[str, Any]] = []
    parser_used = "Direct Text"
    if raw_text and raw_text.strip():
        pages = [{"page_number": 1, "text": raw_text.strip(), "section": "Document"}]
    elif file_bytes:
        if is_image:
            pages, parser_used = await asyncio.to_thread(_extract_image_text_sync, file_bytes)
        elif is_pdf:
            pages, parser_used = await asyncio.to_thread(_extract_pdf_pages_sync, file_bytes)
        else:
            txt = file_bytes.decode("utf-8", errors="ignore").strip()
            pages = [{"page_number": 1, "text": txt, "section": "Document"}] if txt else []
            parser_used = "Plain Text"

    stages.append(
        {
            "stage": "Parse",
            "tool": parser_used,
            "detail": f"Parsed {len(pages)} page(s) from {filename}",
            "ms": int((time.perf_counter() - s1_t) * 1000),
        }
    )

    # Stage 2: MaskVault 2.0 PII Scrubbing BEFORE chunking/embedding (asyncio.to_thread)
    s2_t = time.perf_counter()
    redacted_pages: list[dict[str, Any]] = []
    total_scrubbed = 0
    scrubbed_types: set[str] = set()
    all_redacted_text_parts: list[str] = []

    for p in pages:
        red = await asyncio.to_thread(maskvault_agent.redact_text_sync, p["text"])
        total_scrubbed += len(red.entities_masked)
        for ent in red.entities_masked:
            scrubbed_types.add(str(ent.get("entity_type", "PII")))
        redacted_pages.append({**p, "text": red.redacted_text})
        all_redacted_text_parts.append(red.redacted_text)

    combined_redacted = "\n\n".join(all_redacted_text_parts)
    before_img_b64: Optional[str] = None
    after_img_b64: Optional[str] = None
    pii_status = f"Scrubbed {total_scrubbed} PII entities before indexing"

    if is_image and file_bytes:
        full_raw = "\n".join(p["text"] for p in pages)
        red_for_map = await asyncio.to_thread(maskvault_agent.redact_text_sync, full_raw)
        before_img_b64, after_img_b64, matched_boxes, ocr_eng = await asyncio.to_thread(
            maskvault_agent.redact_image_bytes,
            file_bytes,
            red_for_map.token_map,
            full_raw,
        )
        pii_status = (
            f"Masked {len(matched_boxes)} tight PII box(es) ({ocr_eng})"
            if matched_boxes
            else "0 PII detected — Image safe"
        )

    # Extract effective date from document if present
    eff_date = effective_date
    if not eff_date:
        m_iso = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", combined_redacted)
        if m_iso:
            eff_date = m_iso.group(1)

    stages.append(
        {
            "stage": "PII Scrub (MaskVault 2.0)",
            "tool": "Microsoft Presidio + Indian PII Regex",
            "detail": f"Scrubbed {total_scrubbed} PII entities ({', '.join(sorted(scrubbed_types)) or 'none'}) BEFORE chunking",
            "ms": int((time.perf_counter() - s2_t) * 1000),
        }
    )

    # Stage 3: Structure-aware chunking
    s3_t = time.perf_counter()
    chunks = structure_aware_chunk_pages(
        redacted_pages,
        doc_name=filename,
        family_id=family_id,
        member_id=member_id,
        state=state,
        effective_date=eff_date,
        corpus_type=corpus_type,
    )
    stages.append(
        {
            "stage": "Structure-Aware Chunking",
            "tool": "Table & Section Chunker",
            "detail": f"Created {len(chunks)} metadata-tagged chunk(s) (family_id={family_id})",
            "ms": int((time.perf_counter() - s3_t) * 1000),
        }
    )

    # Stage 4: Embed & Index into Qdrant + BM25
    s4_t = time.perf_counter()
    embed_tool = await rag_engine.index_chunks(chunks)
    stages.append(
        {
            "stage": "Embed & Index (Qdrant + BM25)",
            "tool": f"{embed_tool} → Qdrant + BM25",
            "detail": f"Indexed {len(chunks)} zero-PII chunk(s) into Qdrant vector DB & BM25 sparse index",
            "ms": int((time.perf_counter() - s4_t) * 1000),
        }
    )

    return {
        "doc_name": filename,
        "family_id": family_id,
        "corpus_type": corpus_type,
        "pages_parsed": len(pages),
        "chunks_indexed": len(chunks),
        "pii_scrubbed": total_scrubbed,
        "pii_entity_types": sorted(scrubbed_types),
        "pii_status": pii_status,
        "redacted_text_preview": combined_redacted[:1500],
        "before_image_b64": before_img_b64,
        "after_image_b64": after_img_b64,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "stages": stages,
        "chunks": chunks,
    }
