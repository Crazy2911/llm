from __future__ import annotations

import logging
import shutil
from typing import Any

import numpy as np
from PIL import Image, ImageFilter, ImageOps

logger = logging.getLogger(__name__)


def preprocess_for_ocr(img: Image.Image) -> tuple[Image.Image, float]:
    """
    Upscale and apply local adaptive thresholding so Tesseract handles dotted underlines,
    faint scans, and Indian clinic stamps cleanly without losing box coordinates.
    Returns (preprocessed_image, scale_factor).
    """
    gray = ImageOps.grayscale(img)
    w, h = gray.size
    scale = 2.0 if max(w, h) < 1800 else 1.0
    if scale != 1.0:
        gray = gray.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)

    gray = ImageOps.autocontrast(gray, cutoff=1)
    # Local adaptive threshold via fast Pillow box blur (removes dotted lines & uneven lighting)
    arr = np.asarray(gray, dtype=np.float32)
    local_mean = np.asarray(gray.filter(ImageFilter.BoxBlur(radius=15)), dtype=np.float32)
    binary = np.where(arr < (local_mean - 8.0), 0, 255).astype(np.uint8)
    return Image.fromarray(binary, mode="L"), scale


class LocalOCRRedactionService:
    """
    Zero-API-cost offline OCR word bounding-box & text extractor using `pytesseract`
    with adaptive preprocessing for MaskVault 2.0.
    """

    @property
    def tesseract_available(self) -> bool:
        return shutil.which("tesseract") is not None

    def _run_tsv(self, target_img: Image.Image, scale: float = 1.0) -> list[dict[str, Any]]:
        import pytesseract
        from pytesseract import Output

        data = pytesseract.image_to_data(target_img, config="--oem 3 --psm 6", output_type=Output.DICT)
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
            if conf < 15.0:
                continue
            x = int(round(int(data["left"][i]) / scale))
            y = int(round(int(data["top"][i]) / scale))
            w = int(round(int(data["width"][i]) / scale))
            h = int(round(int(data["height"][i]) / scale))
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
        return boxes

    def extract_word_boxes(self, img: Image.Image) -> tuple[list[dict[str, Any]], str]:
        """Return `{text, x0, y0, x1, y1, block, line}` in original pixel coordinates."""
        if not self.tesseract_available:
            return [], "Local Presidio + Pillow BBox Fallback (install tesseract-ocr for live OCR)"

        try:
            prep_img, scale = preprocess_for_ocr(img)
            prep_boxes = self._run_tsv(prep_img, scale=scale)
            raw_boxes = self._run_tsv(img.convert("RGB"), scale=1.0)
            chosen = prep_boxes if len(prep_boxes) >= len(raw_boxes) else raw_boxes
            return chosen, "Local Tesseract OCR (Adaptive Preprocessed)"
        except Exception as exc:
            logger.warning("pytesseract word bbox extraction failed (%s): %s", type(exc).__name__, exc)
            return [], "Local Presidio + Pillow BBox Fallback"

    def extract_full_text(self, img: Image.Image) -> str:
        if not self.tesseract_available:
            return ""
        try:
            import pytesseract

            prep_img, _ = preprocess_for_ocr(img)
            txt_prep = (pytesseract.image_to_string(prep_img, config="--oem 3 --psm 6") or "").strip()
            txt_raw = (pytesseract.image_to_string(img.convert("RGB"), config="--oem 3 --psm 6") or "").strip()
            return txt_prep if len(txt_prep) >= len(txt_raw) else txt_raw
        except Exception:
            return ""


local_ocr_service = LocalOCRRedactionService()
