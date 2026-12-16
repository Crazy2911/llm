from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import re
import time
from typing import Any, Optional

from PIL import Image

from app.agents.maskvault import maskvault_agent
from rag.chunker import structure_aware_chunk_pages
from rag.sanitizer import (
    humanize_doc_title,
    is_binary_or_garbage,
    resolve_namespace,
    sanitize_extracted_text,
)
from services.ocr_redaction_service import local_ocr_service

logger = logging.getLogger(__name__)

_BINARY_MAGIC_PREFIXES = (b"\x89PNG", b"\xff\xd8\xff", b"%PDF", b"RIFF", b"PK\x03\x04", b"GIF8")


def _extract_pdf_pages_sync(pdf_bytes: bytes) -> tuple[list[dict[str, Any]], str]:
    """Extract page-preserving text from PDF using pdfplumber -> pypdf (never raw-decoding binary PDFs)."""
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
                clean = sanitize_extracted_text(combined)
                if clean and not is_binary_or_garbage(clean):
                    pages.append({"page_number": idx, "text": clean, "section": f"Page {idx}"})
        if pages:
            return pages, "pdfplumber (layout + table parser)"
    except Exception as exc:
        logger.warning("pdfplumber failed (%s), falling back to pypdf", exc)

    # 2. pypdf fallback
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(pdf_bytes))
        for idx, page in enumerate(reader.pages, start=1):
            clean = sanitize_extracted_text(page.extract_text() or "")
            if clean and not is_binary_or_garbage(clean):
                pages.append({"page_number": idx, "text": clean, "section": f"Page {idx}"})
        if pages:
            return pages, "pypdf text extractor"
    except Exception as exc:
        logger.warning("pypdf failed (%s)", exc)

    return [], "pdf-no-text-layer"


def _extract_image_text_sync(image_bytes: bytes) -> tuple[list[dict[str, Any]], str]:
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        txt = sanitize_extracted_text(local_ocr_service.extract_full_text(img))
        if txt and not is_binary_or_garbage(txt):
            return [{"page_number": 1, "text": txt, "section": "Scanned Document"}], "pytesseract OCR (Adaptive)"
    except Exception as exc:
        logger.warning("Image OCR extraction failed (%s)", exc)
    return [], "image-ocr-empty"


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
      1. Structured PDF / Image OCR / Vision extraction (ZERO raw binary decoding!)
      2. Binary & C2PA garbage filtering before chunking
      3. MaskVault 2.0 PII scrubbing BEFORE chunking & embedding
      4. Opaque solid-box PNG redaction preview for image uploads
      5. Structure-aware chunking with doc_id, clean doc_name & namespace isolation
    """
    from rag.engine import rag_engine
    from services.gemini_service import gemini_service

    t0 = time.perf_counter()
    stages: list[dict[str, Any]] = []

    low_fn = (filename or "doc.txt").lower()
    is_image = low_fn.endswith((".png", ".jpg", ".jpeg", ".webp")) or bool(
        file_bytes and file_bytes.startswith((b"\x89PNG", b"\xff\xd8\xff"))
    )
    is_pdf = low_fn.endswith(".pdf") or bool(file_bytes and file_bytes.startswith(b"%PDF"))
    clean_title = humanize_doc_title(filename)
    doc_id = f"doc_{hashlib.md5(f'{family_id}|{filename}|{int(t0 * 1000)}'.encode('utf-8')).hexdigest()[:10]}"
    namespace = resolve_namespace(corpus_type)

    # Stage 1: Parse (NO raw-byte decode on images or binary PDFs)
    s1_t = time.perf_counter()
    pages: list[dict[str, Any]] = []
    parser_used = "Direct Text"
    if raw_text and raw_text.strip():
        clean_raw = sanitize_extracted_text(raw_text)
        if clean_raw and not is_binary_or_garbage(clean_raw):
            pages = [{"page_number": 1, "text": clean_raw, "section": "Document"}]
    elif file_bytes:
        if is_image:
            pages, parser_used = await asyncio.to_thread(_extract_image_text_sync, file_bytes)
            if not pages:
                mime = "image/png" if (low_fn.endswith(".png") or file_bytes.startswith(b"\x89PNG")) else "image/jpeg"
                vis_txt = sanitize_extracted_text(await gemini_service.ocr_image_vision(file_bytes, mime_type=mime))
                if vis_txt and not is_binary_or_garbage(vis_txt):
                    pages = [{"page_number": 1, "text": vis_txt, "section": "Vision OCR"}]
                    parser_used = "Gemini 2.5 Flash Vision OCR"
        elif is_pdf:
            pages, parser_used = await asyncio.to_thread(_extract_pdf_pages_sync, file_bytes)
            if not pages:
                vis_txt = sanitize_extracted_text(
                    await gemini_service.ocr_image_vision(file_bytes, mime_type="application/pdf")
                )
                if vis_txt and not is_binary_or_garbage(vis_txt):
                    pages = [{"page_number": 1, "text": vis_txt, "section": "Scanned PDF (Vision OCR)"}]
                    parser_used = "Gemini 2.5 Flash PDF Vision OCR"
        elif not file_bytes.startswith(_BINARY_MAGIC_PREFIXES):
            try:
                decoded = file_bytes.decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                decoded = ""
            clean_txt = sanitize_extracted_text(decoded)
            if clean_txt and not is_binary_or_garbage(clean_txt):
                pages = [{"page_number": 1, "text": clean_txt, "section": "Document"}]
                parser_used = "Plain Text (Sanitized)"

    stages.append(
        {
            "stage": "Parse",
            "tool": parser_used,
            "detail": (
                f"Parsed {len(pages)} clean page(s) from {clean_title}"
                if pages
                else f"No readable text extracted from {filename} (binary/unreadable content rejected)"
            ),
            "ms": int((time.perf_counter() - s1_t) * 1000),
        }
    )

    # Stage 2: MaskVault 2.0 PII Scrubbing BEFORE chunking/embedding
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
        mime = "image/png" if (low_fn.endswith(".png") or file_bytes.startswith(b"\x89PNG")) else "image/jpeg"
        before_img_b64, after_img_b64, matched_boxes, ocr_eng = await maskvault_agent.redact_image_with_vision_assist(
            file_bytes,
            token_map=red_for_map.token_map,
            known_text=full_raw,
            mime_type=mime,
        )
        pii_status = (
            f"Masked {len(matched_boxes)} solid PII box(es) ({ocr_eng})"
            if matched_boxes
            else "0 PII detected — Document safe"
        )

    eff_date = effective_date
    if not eff_date:
        m_iso = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", combined_redacted)
        if m_iso:
            eff_date = m_iso.group(1)

    stages.append(
        {
            "stage": "PII Scrub (MaskVault 2.0)",
            "tool": "Microsoft Presidio + Indian PII + Solid-Box Redactor",
            "detail": f"Scrubbed {total_scrubbed} PII entities ({', '.join(sorted(scrubbed_types)) or 'none'}) BEFORE chunking",
            "ms": int((time.perf_counter() - s2_t) * 1000),
        }
    )

    # Stage 3: Structure-aware chunking (clean title, doc_id, namespace)
    s3_t = time.perf_counter()
    chunks = structure_aware_chunk_pages(
        redacted_pages,
        doc_name=clean_title,
        doc_id=doc_id,
        family_id=family_id,
        member_id=member_id,
        state=state,
        effective_date=eff_date,
        corpus_type=corpus_type,
        namespace=namespace,
    )
    stages.append(
        {
            "stage": "Structure-Aware Chunking",
            "tool": f"Table & Section Chunker (ns={namespace})",
            "detail": f"Created {len(chunks)} clean chunk(s) (doc_id={doc_id}, family_id={family_id})",
            "ms": int((time.perf_counter() - s3_t) * 1000),
        }
    )

    # Stage 4: Embed & Index into Qdrant + BM25
    s4_t = time.perf_counter()
    embed_tool = await rag_engine.index_chunks(chunks) if chunks else "Skipped (No clean text)"
    stages.append(
        {
            "stage": "Embed & Index (Qdrant + BM25)",
            "tool": f"{embed_tool} → Qdrant + BM25",
            "detail": f"Indexed {len(chunks)} zero-PII chunk(s) into Qdrant & BM25 ({namespace})",
            "ms": int((time.perf_counter() - s4_t) * 1000),
        }
    )

    return {
        "doc_id": doc_id,
        "doc_name": clean_title,
        "raw_filename": filename,
        "namespace": namespace,
        "family_id": family_id,
        "corpus_type": corpus_type,
        "pages_parsed": len(pages),
        "chunks_indexed": len(chunks),
        "pii_scrubbed": total_scrubbed,
        "pii_entity_types": sorted(scrubbed_types),
        "pii_status": pii_status,
        "redacted_text_preview": combined_redacted[:2500],
        "before_image_b64": before_img_b64,
        "after_image_b64": after_img_b64,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "stages": stages,
        "chunks": chunks,
        "ingestion_error": None if chunks else f"Could not extract clean readable text from {filename}. Ensure clear image/PDF text.",
    }
