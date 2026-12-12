from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

from app.config import settings
from app.providers.aws.session import get_boto_session, track_aws_cost
from app.providers.base import OCRProvider


class AwsTextractOCRProvider(OCRProvider):
    """
    Verified ap-southeast-2 Document & Image Extraction Provider:
      - Default (zero AccessDenied latency in ap-southeast-2 sandbox SCP):
        * Images: live Amazon Rekognition (`detect_text`) + Bedrock Nova Pro Vision (`apac.amazon.nova-pro-v1:0`)
        * PDFs: `pdfplumber` text/table extraction + Bedrock Nova Pro structured cleanup on sparse scans
      - Optional Textract path (when `AWS_ENABLE_TEXTRACT=true`): Amazon Textract TABLES/FORMS.
    """

    tool_label = "AWS Rekognition + Bedrock Nova Pro + pdfplumber"

    def _blocks_to_text_and_tables(self, blocks: list[dict[str, Any]]) -> tuple[str, list[list[str]]]:
        by_id = {b["Id"]: b for b in blocks if "Id" in b}
        lines = [b["Text"] for b in blocks if b.get("BlockType") == "LINE" and "Text" in b]
        rows_out: list[list[str]] = []

        for b in blocks:
            if b.get("BlockType") == "TABLE":
                cells: dict[tuple[int, int], str] = {}
                for rel in b.get("Relationships", []):
                    if rel.get("Type") == "CHILD":
                        for cid in rel.get("Ids", []):
                            cell = by_id.get(cid, {})
                            if cell.get("BlockType") == "CELL":
                                r_idx = int(cell.get("RowIndex", 1))
                                c_idx = int(cell.get("ColumnIndex", 1))
                                words = []
                                for crel in cell.get("Relationships", []):
                                    if crel.get("Type") == "CHILD":
                                        for wid in crel.get("Ids", []):
                                            wb = by_id.get(wid, {})
                                            if wb.get("BlockType") == "WORD" and wb.get("Text"):
                                                words.append(wb["Text"])
                                cells[(r_idx, c_idx)] = " ".join(words)
                if cells:
                    max_r = max(r for r, _ in cells)
                    max_c = max(c for _, c in cells)
                    for r in range(1, max_r + 1):
                        rows_out.append([cells.get((r, c), "") for c in range(1, max_c + 1)])

        return "\n".join(lines), rows_out

    def _extract_via_verified_services(
        self, file_bytes: bytes, filename: str
    ) -> tuple[str, list[list[str]]]:
        """Zero-Textract live path: pdfplumber (PDF) or Rekognition detect_text + Bedrock Nova Pro Vision (image)."""
        import io

        sess = get_boto_session(settings.aws_region)
        low_name = filename.lower()

        if low_name.endswith(".pdf"):
            text_parts: list[str] = []
            tables_out: list[list[str]] = []
            try:
                import pdfplumber

                with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                    for page in pdf.pages:
                        pt = page.extract_text() or ""
                        if pt.strip():
                            text_parts.append(pt)
                        for tbl in page.extract_tables() or []:
                            for row in tbl:
                                clean_row = [(c or "").strip() for c in row]
                                if any(clean_row):
                                    tables_out.append(clean_row)
            except Exception:
                pass
            extracted = "\n".join(text_parts).strip()
            if extracted:
                return extracted, tables_out
            return file_bytes.decode("utf-8", errors="ignore"), tables_out

        # Image upload (PNG/JPG/WEBP): Live Amazon Rekognition detect_text + Bedrock Nova Pro Vision
        lines: list[str] = []
        try:
            rek = sess.client("rekognition")
            rek_resp = rek.detect_text(Image={"Bytes": file_bytes})
            track_aws_cost(0.001)
            lines = [
                d["DetectedText"]
                for d in rek_resp.get("TextDetections", [])
                if d.get("Type") == "LINE" and float(d.get("Confidence", 0.0)) >= 65.0
            ]
        except Exception:
            pass

        # Enrich with Bedrock Nova Pro Vision for dense prescriptions / hospital bill tables
        vision_text = ""
        try:
            br = get_boto_session(settings.aws_bedrock_region).client("bedrock-runtime")
            fmt = "png" if file_bytes[:8].startswith(b"\x89PNG") else "jpeg"
            resp = br.converse(
                modelId=settings.effective_nova_pro_model_id,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"image": {"format": fmt, "source": {"bytes": file_bytes}}},
                            {
                                "text": (
                                    "Transcribe all medications, dosages, frequencies, or itemized bill lines "
                                    "verbatim from this document image. Preserve table rows on separate lines."
                                )
                            },
                        ],
                    }
                ],
                inferenceConfig={"maxTokens": 900, "temperature": 0.1},
            )
            track_aws_cost(0.0025)
            blocks = resp.get("output", {}).get("message", {}).get("content", [])
            vision_text = "".join(b.get("text", "") for b in blocks if "text" in b).strip()
        except Exception:
            pass

        combined = "\n".join(part for part in ["\n".join(lines), vision_text] if part.strip()).strip()
        return combined, []

    async def extract_text(self, file_bytes: bytes, filename: str) -> str:
        text, _ = await self.extract_text_and_tables(file_bytes, filename)
        return text

    async def extract_text_and_tables(
        self, file_bytes: bytes, filename: str
    ) -> tuple[str, list[list[str]]]:
        if not settings.use_textract_api:
            return await asyncio.to_thread(self._extract_via_verified_services, file_bytes, filename)

        def _call() -> tuple[str, list[list[str]]]:
            sess = get_boto_session(settings.aws_region)
            textract = sess.client("textract")

            if filename.lower().endswith(".pdf"):
                s3 = sess.client("s3")
                key = f"textract-in/{uuid.uuid4().hex[:10]}_{filename}"
                s3.put_object(
                    Bucket=settings.aws_s3_bucket,
                    Key=key,
                    Body=file_bytes,
                    ContentType="application/pdf",
                )
                start = textract.start_document_analysis(
                    DocumentLocation={
                        "S3Object": {"Bucket": settings.aws_s3_bucket, "Name": key}
                    },
                    FeatureTypes=["TABLES", "FORMS"],
                )
                job_id = start["JobId"]
                deadline = time.time() + 20.0
                blocks: list[dict[str, Any]] = []
                while time.time() < deadline:
                    res = textract.get_document_analysis(JobId=job_id)
                    status = res["JobStatus"]
                    if status == "SUCCEEDED":
                        blocks = res.get("Blocks", [])
                        break
                    if status == "FAILED":
                        raise RuntimeError("Textract TABLES/FORMS PDF analysis failed")
                    time.sleep(1.2)
                if not blocks:
                    raise TimeoutError("Textract PDF analysis timed out")
                track_aws_cost(0.015)
                return self._blocks_to_text_and_tables(blocks)

            resp = textract.analyze_document(
                Document={"Bytes": file_bytes},
                FeatureTypes=["TABLES", "FORMS"],
            )
            track_aws_cost(0.015)
            return self._blocks_to_text_and_tables(resp.get("Blocks", []))

        return await asyncio.to_thread(_call)
