from __future__ import annotations

import asyncio
from typing import Any

from app.config import settings
from app.providers.aws.session import get_boto_session, track_aws_cost


class AwsRekognitionProvider:
    """
    Real Amazon Rekognition (`detect_labels`, `detect_text`) so ANY unseen fridge photo or
    pill-strip image automatically extracts food items and printed medication text.
    """

    tool_label = "AWS Rekognition"

    async def analyze_fridge_or_pills(self, image_bytes: bytes) -> dict[str, Any]:
        if not settings.use_aws:
            raise RuntimeError("USE_AWS=false")

        def _call() -> dict[str, Any]:
            rek = get_boto_session(settings.aws_region).client("rekognition")
            lbl_resp = rek.detect_labels(
                Image={"Bytes": image_bytes},
                MaxLabels=18,
                MinConfidence=65.0,
            )
            txt_resp = rek.detect_text(Image={"Bytes": image_bytes})
            track_aws_cost(0.002)

            labels = [
                {"name": l["Name"], "confidence": round(float(l["Confidence"]), 1)}
                for l in lbl_resp.get("Labels", [])
            ]
            lines = [
                d["DetectedText"]
                for d in txt_resp.get("TextDetections", [])
                if d.get("Type") == "LINE" and d.get("Confidence", 0) >= 70.0
            ]
            return {
                "labels": labels,
                "detected_text_lines": lines,
                "source": "AWS Rekognition (detect_labels + detect_text)",
            }

        return await asyncio.to_thread(_call)


rekognition_provider = AwsRekognitionProvider()
