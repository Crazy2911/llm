from __future__ import annotations

import asyncio
from typing import Any

from app.config import settings
from app.providers.aws.session import get_boto_session, track_aws_cost


class AwsComprehendMedicalProvider:
    """
    Real Amazon Comprehend Medical (`detect_entities_v2`, `detect_phi`, `infer_rx_norm`)
    for generalizing to ANY unseen prescription, clinical note, or hospital discharge PDF.
    """

    tool_label = "AWS Comprehend Medical"

    async def extract_medications_and_phi(self, text: str) -> dict[str, Any]:
        if not settings.use_aws:
            raise RuntimeError("USE_AWS=false")

        def _call() -> dict[str, Any]:
            cm = get_boto_session(settings.aws_bedrock_region).client("comprehendmedical")
            snippet = text[:18000]
            ent_resp = cm.detect_entities_v2(Text=snippet)
            rx_resp = cm.infer_rx_norm(Text=snippet)
            phi_resp = cm.detect_phi(Text=snippet)
            track_aws_cost(0.004)

            meds: list[dict[str, Any]] = []
            for rx in rx_resp.get("Entities", []):
                top_concept = (rx.get("RxNormConcepts") or [{}])[0]
                dosage = ""
                freq = "Once daily"
                for attr in rx.get("Attributes", []):
                    if attr.get("Type") == "DOSAGE":
                        dosage = attr.get("Text", "")
                    elif attr.get("Type") == "FREQUENCY":
                        freq = attr.get("Text", "")
                meds.append(
                    {
                        "brand_name": rx.get("Text", ""),
                        "generic_salt": top_concept.get("Description", rx.get("Text", "")),
                        "rxnorm_code": top_concept.get("Code", ""),
                        "dosage_mg": dosage or "As prescribed",
                        "frequency": freq,
                        "confidence": round(float(rx.get("Score", 0.9)), 3),
                    }
                )

            conditions = [
                e.get("Text", "")
                for e in ent_resp.get("Entities", [])
                if e.get("Category") == "MEDICAL_CONDITION" and e.get("Score", 0) >= 0.7
            ]
            phi = [
                {
                    "type": p.get("Type", "PHI"),
                    "text": p.get("Text", ""),
                    "start": p.get("BeginOffset", 0),
                    "end": p.get("EndOffset", 0),
                }
                for p in phi_resp.get("Entities", [])
            ]
            return {
                "medications": meds,
                "conditions": list(dict.fromkeys(conditions)),
                "phi": phi,
                "source": "AWS Comprehend Medical (RxNorm + NER + PHI)",
            }

        return await asyncio.to_thread(_call)


comprehend_medical_provider = AwsComprehendMedicalProvider()
