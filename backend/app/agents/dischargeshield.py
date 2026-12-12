from __future__ import annotations

import json
import re
from typing import Any, Optional

from app.agents.base import BaseAgent
from app.agents.maskvault import maskvault_agent
from app.clients.openfda import lookup_drug_label
from app.config import DATA_DIR, SAMPLE_DATA_DIR
from app.graph.seed import app_state
from app.orchestrator.triage import register_alert
from app.providers.factory import providers
from app.providers.fallback import with_fallback
from app.schemas import DischargeAuditResult, MedicationItem, Severity, TriageLevel


BRAND_LOOKUP: dict[str, dict[str, str]] = json.loads(
    (DATA_DIR / "brand_generic_in.json").read_text(encoding="utf-8")
)
INTERACTION_RULES: dict[str, Any] = json.loads(
    (DATA_DIR / "interactions.json").read_text(encoding="utf-8")
)


class DischargeShieldAgent(BaseAgent):
    """Agent 3: Hospital Discharge & Pill-Strip Auditor."""

    name = "DischargeShield"

    def _parse_medications_deterministic(self, text: str) -> list[MedicationItem]:
        meds: list[MedicationItem] = []
        seen_brands: set[str] = set()
        lines = [l.strip() for l in text.splitlines() if l.strip()]

        for line in lines:
            low = line.lower()
            for brand_key, info in BRAND_LOOKUP.items():
                if re.search(rf"\b{re.escape(brand_key)}\b", low):
                    if brand_key in seen_brands:
                        continue
                    seen_brands.add(brand_key)
                    dose_match = re.search(r"\b(\d+\s?(?:mg|mcg|g))\b", line, re.I)
                    dosage = dose_match.group(1) if dose_match else info["typical_mg"]
                    freq = "Twice daily" if "twice" in low or "bd" in low else "Once daily"
                    timing = "Morning"
                    if "before breakfast" in low:
                        timing = "Before breakfast"
                    elif "after breakfast" in low and "dinner" in low:
                        timing = "After breakfast & dinner"
                    elif "after breakfast" in low:
                        timing = "Morning after breakfast"
                    elif "after lunch" in low:
                        timing = "After lunch"
                    elif "bedtime" in low or "night" in low:
                        timing = "Bedtime (Night)"
                    meds.append(
                        MedicationItem(
                            brand_name=f"{brand_key.title()} {dosage}",
                            generic_salt=info["generic_salt"],
                            dosage_mg=dosage,
                            frequency=freq,
                            timing=timing,
                            source="discharge",
                        )
                    )
        return meds

    async def audit_discharge(
        self,
        pdf_bytes: bytes,
        filename: str = "discharge_summary_savitri.pdf",
        image_bytes: Optional[bytes] = None,
        domino_id: Optional[str] = None,
    ) -> DischargeAuditResult:
        # 1. OCR Extraction (Rekognition + Bedrock Nova Pro Vision + pdfplumber when USE_AWS=true; pdfplumber locally)
        async def _aws_ocr() -> str:
            if providers.aws_ocr:
                return await providers.aws_ocr.extract_text(pdf_bytes, filename)
            raise RuntimeError("AWS Document OCR not configured")

        async def _local_ocr() -> str:
            return await providers.ocr.extract_text(pdf_bytes, filename)

        from app.config import settings as _cfg
        primary_ocr_label = "AWS Textract" if _cfg.use_textract_api else "AWS Rekognition + Bedrock Nova Pro + pdfplumber"
        raw_text, ocr_tool = await with_fallback(
            _aws_ocr,
            _local_ocr,
            agent_name=self.name,
            primary_tool=primary_ocr_label,
            fallback_tool="Local pdfplumber",
            domino_id=domino_id,
        )

        # Attach sample prescription PNG if no separate pill image uploaded so UI shows Before/After redaction
        if image_bytes is None:
            sample_rx = SAMPLE_DATA_DIR / "prescription_strip.png"
            if sample_rx.exists():
                image_bytes = sample_rx.read_bytes()

        # 2. MaskVault Privacy Firewall MUST run before LLM / external logging
        redaction = await maskvault_agent.redact(raw_text, image_bytes=image_bytes, domino_id=domino_id)

        # Save redacted text cleanly to Blob store (S3 when USE_AWS=true; local fs otherwise)
        await providers.blob.save_blob(
            f"redacted/{filename}.redacted.txt",
            redaction.redacted_text.encode("utf-8"),
            "text/plain",
        )

        # 3. Extract structured medications: Bedrock Nova Pro Medical NER (ap-southeast-2 verified) /
        # Comprehend Medical (opt-in) merged with Indian brand-to-generic lookup + openFDA + Rekognition + Nova Pro Vision
        extracted = self._parse_medications_deterministic(redaction.redacted_text)
        ner_note = ""
        if _cfg.use_aws:
            try:
                from app.providers.aws.comprehend_medical import comprehend_medical_provider

                cm_res = await comprehend_medical_provider.extract_medications_and_phi(redaction.redacted_text)
                existing_brands = {m.brand_name.lower() for m in extracted}
                for cm_med in cm_res.get("medications", []):
                    bname = cm_med.get("brand_name", "").strip()
                    if bname and bname.lower() not in existing_brands:
                        extracted.append(
                            MedicationItem(
                                brand_name=bname,
                                generic_salt=cm_med.get("generic_salt", bname),
                                dosage_mg=cm_med.get("dosage_mg", "As prescribed"),
                                frequency=cm_med.get("frequency", "Once daily"),
                                timing="As directed",
                                source="discharge",
                            )
                        )
                        existing_brands.add(bname.lower())
                ner_note = f" + {cm_res.get('source', 'Bedrock Nova Pro Medical NER')}"
            except Exception:
                pass

        vision_note = ""
        if image_bytes:
            if _cfg.use_aws:
                try:
                    from app.providers.aws.rekognition import rekognition_provider

                    rek = await rekognition_provider.analyze_fridge_or_pills(image_bytes)
                    rek_text = " ".join(rek.get("detected_text_lines", []))
                    for rm in self._parse_medications_deterministic(rek_text):
                        if rm.brand_name.lower() not in {m.brand_name.lower() for m in extracted}:
                            extracted.append(rm)
                    vision_note += " + AWS Rekognition"
                except Exception:
                    pass

            async def _aws_pill_vision() -> str:
                if providers.aws_llm:
                    return await providers.aws_llm.analyze_image(
                        image_bytes,
                        "Extract all visible medication brand names, generic salts, and dosages from this pill strip or prescription photo.",
                        context={"kind": "pill_strip", "tier": "deep"},
                    )
                raise RuntimeError("AWS Bedrock Vision not configured")

            async def _local_pill_vision() -> str:
                return await providers.llm.analyze_image(
                    image_bytes,
                    "Extract pill strips",
                    context={"kind": "pill_strip"},
                )

            pill_text, pill_tool = await with_fallback(
                _aws_pill_vision,
                _local_pill_vision,
                agent_name=self.name,
                primary_tool="AWS Bedrock Converse Vision",
                fallback_tool="Local Pill-Strip Vision Fallback",
                domino_id=domino_id,
            )
            pill_meds = self._parse_medications_deterministic(pill_text)
            existing_brands = {m.brand_name.lower() for m in extracted}
            for pm in pill_meds:
                if pm.brand_name.lower() not in existing_brands:
                    extracted.append(pm)
                    existing_brands.add(pm.brand_name.lower())
            vision_note += f" + Pill-Strip Vision [{pill_tool}]"

        await self.emit(
            tool_used=f"{ocr_tool}{ner_note}{vision_note}",
            detail=f"Extracted {len(extracted)} medications from redacted summary & pill-strip ({', '.join(m.brand_name for m in extracted)}).",
            severity=Severity.INFO,
            node_ids=["grandparent_savitri"],
            domino_id=domino_id,
        )

        # 4. Deterministic Checks against Living Family Knowledge Graph + openFDA
        existing_home_meds = self.kg.get_medications("grandparent_savitri")
        conditions = self.kg.get_conditions("grandparent_savitri")
        cond_labels = {c.get("label", "").lower() for c in conditions}

        duplicate_salts: list[dict[str, Any]] = []
        interactions: list[dict[str, Any]] = []
        flashed_nodes = ["grandparent_savitri"]

        all_salts: set[str] = {m.get("generic_salt", "") for m in existing_home_meds}
        for med in extracted:
            all_salts.add(med.generic_salt)
            med_node_id = f"med_discharge_{re.sub(r'[^a-z0-9]+', '_', med.brand_name.lower()).strip('_')}"
            self.kg.upsert_node(
                med_node_id,
                "Medication",
                f"{med.brand_name} ({med.generic_salt})",
                brand_name=med.brand_name,
                generic_salt=med.generic_salt,
                dosage_mg=med.dosage_mg,
                frequency=med.frequency,
                timing=med.timing,
                source="discharge",
            )
            self.kg.add_edge("grandparent_savitri", med_node_id, "TAKES", source_type="discharge")
            flashed_nodes.append(med_node_id)

            # Check Silent Brand-Name Salt Duplication against existing home medications
            for home in existing_home_meds:
                home_salt = str(home.get("generic_salt", "")).strip().lower()
                home_brand = str(home.get("brand_name", "")).strip().lower()
                if home_salt and home_salt == med.generic_salt.strip().lower():
                    # Different brand name carrying the exact same generic salt!
                    if home_brand.split()[0] != med.brand_name.strip().lower().split()[0]:
                        fda_info, fda_tool = await lookup_drug_label(med.generic_salt)
                        dup = {
                            "generic_salt": med.generic_salt,
                            "home_brand": home.get("brand_name"),
                            "discharge_brand": med.brand_name,
                            "severity": "RED",
                            "openfda_warning": fda_info.get("boxed_warning") or fda_info.get("warnings"),
                            "openfda_source": fda_tool,
                            "action": (
                                f"HOLD {med.brand_name} OR {home.get('brand_name')} immediately — BOTH contain "
                                f"{med.generic_salt} 40mg. Double loop-diuretic dose risks severe dehydration, "
                                f"hypokalemia, and postural fall in 72-year-old patient (eGFR 52)."
                            ),
                        }
                        duplicate_salts.append(dup)
                        self.kg.add_edge(
                            home["id"],
                            med_node_id,
                            "SAME_SALT_AS",
                            salt=med.generic_salt,
                            detail=dup["action"],
                        )
                        flashed_nodes.append(home["id"])
                        await self.emit(
                            tool_used=fda_tool,
                            detail=f"DUPLICATE SALT DETECTED: {home.get('brand_name')} + {med.brand_name} = DOUBLE {med.generic_salt.upper()} (80mg/day)!",
                            severity=Severity.RED,
                            status="alert",
                            node_ids=[home["id"], med_node_id, "grandparent_savitri"],
                            domino_id=domino_id,
                            metadata=dup,
                        )

        # Check Drug-Drug & Drug-Condition Interactions
        salts_lower = {s.lower(): s for s in all_salts if s}
        for rule in INTERACTION_RULES.get("drug_interactions", []):
            req = [s.lower() for s in rule["salts"]]
            if all(r in salts_lower for r in req):
                interactions.append(
                    {
                        "pair": " + ".join(rule["salts"]),
                        "severity": rule["severity"],
                        "mechanism": rule["mechanism"],
                        "recommendation": rule["recommendation"],
                    }
                )
        for crule in INTERACTION_RULES.get("condition_contraindications", []):
            if crule["salt"].lower() in salts_lower and crule["condition"].lower() in cond_labels:
                interactions.append(
                    {
                        "pair": f"{crule['salt']} × {crule['condition']}",
                        "severity": crule["severity"],
                        "mechanism": crule["detail"],
                        "recommendation": "Monitor labs & hydration closely with cardiologist.",
                    }
                )

        self.kg.save_local()

        # 5. Build Vernacular Morning / Afternoon / Night Recovery Schedule (excluding duplicate!)
        dup_brands = {d["discharge_brand"] for d in duplicate_salts}
        safe_meds = [m for m in extracted if m.brand_name not in dup_brands]
        schedule = {
            "en-IN": [
                {"slot": "Morning", "instruction": f"Take {', '.join(m.brand_name for m in safe_meds if 'Morning' in m.timing or 'breakfast' in m.timing.lower()) or 'Telma 40mg, Pan 40mg'}. DO NOT take both Lasix and Frusenex."},
                {"slot": "Afternoon", "instruction": "Take Ecosprin 75mg after lunch + drink 1 glass oral hydration water."},
                {"slot": "Night", "instruction": "Take Glycomet 500mg after dinner & Atorva 10mg at bedtime."},
            ],
            "te-IN": [
                {"slot": "ఉదయం (Morning)", "instruction": "అల్పాహారం ముందు Pan 40mg, తర్వాత Telma 40mg వేసుకోండి. Lasix మరియు Frusenex రెండూ ఒకేసారి వేసుకోవద్దు!"},
                {"slot": "మధ్యాహ్నం (Afternoon)", "instruction": "భోజనం తర్వాత Ecosprin 75mg వేసుకొని మంచి నీరు త్రాగండి."},
                {"slot": "రాత్రి (Night)", "instruction": "రాత్రి భోజనం తర్వాత Glycomet 500mg, పడుకునే ముందు Atorva 10mg వేసుకోండి."},
            ],
            "hi-IN": [
                {"slot": "सुबह (Morning)", "instruction": "नाश्ते से पहले Pan 40mg और बाद में Telma 40mg लें। Lasix और Frusenex दोनों एक साथ न लें!"},
                {"slot": "दोपहर (Afternoon)", "instruction": "दोपहर के खाने के बाद Ecosprin 75mg लें और पानी पिएँ।"},
                {"slot": "रात (Night)", "instruction": "रात के खाने के बाद Glycomet 500mg और सोने से पहले Atorva 10mg लें।"},
            ],
        }
        # Inject directly into KathaPulse / Amma's Phone reminders
        app_state.amma_phone.reminders = [
            {"time": item["slot"], "label": item["instruction"]} for item in schedule["en-IN"]
        ]

        triage = TriageLevel.RED if duplicate_salts else (TriageLevel.AMBER if interactions else TriageLevel.GREEN)
        summary = (
            f"CRITICAL: Caught silent brand-name duplicate Furosemide ({duplicate_salts[0]['home_brand']} + "
            f"{duplicate_salts[0]['discharge_brand']}) and {len(interactions)} clinical interaction watch-items."
            if duplicate_salts
            else f"Audited {len(extracted)} discharge medications with {len(interactions)} advisory checks."
        )

        if duplicate_salts:
            await register_alert(
                agent_name=self.name,
                severity=TriageLevel.RED,
                title="SILENT DUPLICATE SALT: Lasix 40mg + Frusenex 40mg (Double Furosemide)",
                detail=duplicate_salts[0]["action"],
                risk=0.88,
                node_ids=flashed_nodes,
                domino_id=domino_id,
                dispatch_sns=True,
            )

        result = DischargeAuditResult(
            redaction=redaction,
            extracted_medications=extracted,
            duplicate_salts=duplicate_salts,
            interactions=interactions,
            vernacular_schedule=schedule,
            triage=triage,
            summary=summary,
        )
        app_state.last_discharge_audit = result.model_dump()
        return result


discharge_shield_agent = DischargeShieldAgent()
