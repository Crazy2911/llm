from __future__ import annotations

import logging
import re
import shutil
from typing import Any

from PIL import Image

logger = logging.getLogger(__name__)


class LocalOCRRedactionService:
    """
    Zero-API-cost offline OCR word bounding-box extractor using `pytesseract` (Tesseract OCR)
    for MaskVault tight PII Gaussian blurring. Works 100% locally with zero AWS Rekognition calls.
    """

    @property
    def tesseract_available(self) -> bool:
        return shutil.which("tesseract") is not None

    def extract_word_boxes(self, img: Image.Image) -> tuple[list[dict[str, Any]], str]:
        """
        Return list of `{text, x0, y0, x1, y1}` in pixel coordinates plus engine label.
        Falls back cleanly if `tesseract` binary is not installed on the local dev machine.
        """
        if not self.tesseract_available:
            return [], "Local Presidio + Pillow BBox Fallback (install tesseract-ocr for live OCR)"

        try:
            import pytesseract
            from pytesseract import Output

            data = pytesseract.image_to_data(img, output_type=Output.DICT)
            n = len(data.get("text", []))
            boxes: list[dict[str, Any]] = []
            for i in range(n):
                txt = (data["text"][i] or "").strip()
                if not txt:
                    continue
                conf_raw = data.get("conf", ["-1"])[i]
                try:
                    conf = float(conf_raw)
                except Exception:
                    conf = 0.0
                if conf < 20.0:
                    continue
                x = int(data["left"][i])
                y = int(data["top"][i])
                w = int(data["width"][i])
                h = int(data["height"][i])
                if w <= 2 or h <= 2:
                    continue
                boxes.append(
                    {
                        "text": txt,
                        "x0": x,
                        "y0": y,
                        "x1": x + w,
                        "y1": y + h,
                        "block": int(data.get("block_num", [0])[i]),
                        "line": int(data.get("line_num", [0])[i]),
                    }
                )
            return boxes, "Local Tesseract OCR (pytesseract)"
        except Exception as exc:
            logger.warning("pytesseract word bbox extraction failed (%s): %s", type(exc).__name__, exc)
            return [], "Local Presidio + Pillow BBox Fallback"

    def extract_full_text(self, img: Image.Image) -> str:
        if not self.tesseract_available:
            return ""
        try:
            import pytesseract

            return (pytesseract.image_to_string(img) or "").strip()
        except Exception:
            return ""


local_ocr_service = LocalOCRRedactionService()
