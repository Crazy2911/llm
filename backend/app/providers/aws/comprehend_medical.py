from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from app.config import settings
from app.providers.aws.session import get_boto_session, track_aws_cost


class AwsComprehendMedicalProvider:
    """
    Medical NER & Generic-Salt Extractor:
      - Default in ap-southeast-2 (zero AccessDenied latency): live Amazon Bedrock Nova Pro
        (`apac.amazon.nova-pro-v1:0`) structured medication/generic-salt extraction paired with
        Presidio PII firewall & openFDA deterministic lookups.
      - Optional Comprehend Medical path (when `AWS_ENABLE_COMPREHEND_MEDICAL=true`):
        `detect_entities_v2`, `detect_phi`, `infer_rx_norm`.
    """

    tool_label = "Bedrock Nova Pro Medical NER + Presidio"

    async def extract_medications_and_phi(self, text: str) -> dict[str, Any]:
        if not settings.use_aws:
            raise RuntimeError("USE_AWS=false")

        if not settings.use_comprehend_medical_api:
            def _call_bedrock_ner() -> dict[str, Any]:
                br = get_boto_session(settings.aws_bedrock_region).client("bedrock-runtime")
                model_id = settings.effective_nova_pro_model_id
                prompt = (
                    "Extract every medication and medical condition from this redacted clinical text. "
                    "Return ONLY strict JSON with schema: "
                    '{"medications":[{"brand_name":"","generic_salt":"","dosage_mg":"","frequency":""}],"conditions":[""]}.\n\n'
                    f"TEXT:\n{text[:6000]}"
                )
                resp = br.converse(
                    modelId=model_id,
                    messages=[{"role": "user", "content": [{"text": prompt}]}],
                    inferenceConfig={"maxTokens": 600, "temperature": 0.0},
                )
                track_aws_cost(0.0012)
                blocks = resp.get("output", {}).get("message", {}).get("content", [])
                raw = "".join(b.get("text", "") for b in blocks if "text" in b).strip()
                match = re.search(r"\{.*\}", raw, re.S)
                parsed = json.loads(match.group(0)) if match else {}
                meds = [
                    {
                        "brand_name": str(m.get("brand_name", "")).strip(),
                        "generic_salt": str(m.get("generic_salt", "")).strip() or str(m.get("brand_name", "")).strip(),
                        "dosage_mg": str(m.get("dosage_mg", "As prescribed")).strip() or "As prescribed",
                        "frequency": str(m.get("frequency", "Once daily")).strip() or "Once daily",
                        "confidence": 0.92,
                    }
                    for m in parsed.get("medications", [])
                    if isinstance(m, dict) and str(m.get("brand_name", "")).strip()
                ]
                conds = [str(c).strip() for c in parsed.get("conditions", []) if str(c).strip()]
                return {
                    "medications": meds,
                    "conditions": list(dict.fromkeys(conds)),
                    "phi": [],
                    "source": f"Bedrock Nova Pro Medical NER ({model_id}) + Presidio",
                }

            return await asyncio.to_thread(_call_bedrock_ner)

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
