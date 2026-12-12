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
    Amazon Textract (`analyze_document` with TABLES & FORMS for unseen hospital bills/prescriptions,
    plus async S3 `start_document_analysis` for multi-page PDFs).
    """

    tool_label = "AWS Textract (TABLES/FORMS)"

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

    async def extract_text(self, file_bytes: bytes, filename: str) -> str:
        text, _ = await self.extract_text_and_tables(file_bytes, filename)
        return text

    async def extract_text_and_tables(
        self, file_bytes: bytes, filename: str
    ) -> tuple[str, list[list[str]]]:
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
