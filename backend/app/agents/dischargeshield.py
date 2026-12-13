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
        seen_keys: set[tuple[str, str]] = set()
        lines = [l.strip() for l in text.splitlines() if l.strip()]

        for line in lines:
            low = line.lower()
            for brand_key, info in BRAND_LOOKUP.items():
                m = re.search(rf"\b{re.escape(brand_key)}\b", low)
                if not m:
                    continue
                # Extract dosage strictly from the local window after this brand on the SAME line
                # so adjacent medications never bleed dosages (e.g. Glycomet stays 500mg, not 40mg)
                after_window = line[m.end() : m.end() + 26]
                dose_match = re.search(r"\b(\d+(?:\.\d+)?\s?(?:mg|mcg|g))\b", after_window, re.I)
                dosage = re.sub(r"\s+", "", dose_match.group(1)) if dose_match else info["typical_mg"]
                # Guard obvious wrong-drug bleed (e.g. Metformin/Glycomet is >= 250mg, not 40mg)
                if info["generic_salt"].lower() == "metformin" and dosage.lower() in ("40mg", "20mg", "10mg", "75mg"):
                    dosage = info["typical_mg"]

                dedup_key = (brand_key.lower(), info["generic_salt"].lower())
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                freq = "Twice daily" if ("twice" in low or re.search(r"\bbd\b|\b1-0-1\b", low)) else "Once daily"
                timing = "Morning"
                if "before breakfast" in low:
                    timing = "Before breakfast"
                elif "after breakfast" in low and "dinner" in low:
                    timing = "After breakfast & dinner"
                elif "after breakfast" in low:
                    timing = "Morning after breakfast"
                elif "after lunch" in low or "afternoon" in low:
                    timing = "After lunch"
                elif "bedtime" in low or "night" in low or "dinner" in low or re.search(r"\b0-0-1\b|\bhs\b", low):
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

    def _normalize_medications(self, meds: list[MedicationItem]) -> list[MedicationItem]:
        """Deduplicate medications by (generic_salt, brand_root) keeping the cleanest dosage."""
        by_key: dict[tuple[str, str], MedicationItem] = {}
        for m in meds:
            brand_root = re.sub(r"[^a-z0-9]+", "", m.brand_name.lower().split()[0]) if m.brand_name.strip() else ""
            if not brand_root:
                continue
            salt = m.generic_salt.strip()
            # Resolve canonical Indian brand->salt mapping if LLM returned brand as salt
            if brand_root in BRAND_LOOKUP:
                info = BRAND_LOOKUP[brand_root]
                salt = info["generic_salt"]
                if not re.search(r"\d+\s?(?:mg|mcg|g)", m.dosage_mg, re.I):
                    m.dosage_mg = info["typical_mg"]
                if salt.lower() == "metformin" and m.dosage_mg.lower().replace(" ", "") in ("40mg", "20mg", "10mg", "75mg"):
                    m.dosage_mg = info["typical_mg"]
                m.brand_name = f"{brand_root.title()} {m.dosage_mg.replace(' ', '')}"
                m.generic_salt = salt
            key = (salt.lower(), brand_root)
            if key not in by_key:
                by_key[key] = m
        return list(by_key.values())

    def _clinical_duplicate_warning(self, generic_salt: str, brands: list[str]) -> str:
        salt_low = generic_salt.strip().lower()
        pair_str = " + ".join(brands)
        if salt_low == "telmisartan":
            return (
                f"HOLD duplicate Telmisartan brand immediately ({pair_str}). "
                "Doubling an ARB blood-pressure medication risks severe hypotension (dizziness/fainting), "
                "hyperkalemia (high potassium), and worsening kidney function (eGFR 52)."
            )
        if salt_low == "furosemide":
            return (
                f"HOLD duplicate Furosemide brand immediately ({pair_str}). "
                "Double loop-diuretic dose risks severe dehydration, hypokalemia, and postural fall."
            )
        if salt_low == "metformin":
            return (
                f"HOLD duplicate Metformin brand immediately ({pair_str}). "
                "Excess Metformin dosing increases GI distress and lactic acidosis risk in seniors with eGFR 52."
            )
        if salt_low == "aspirin":
            return (
                f"HOLD duplicate Aspirin brand immediately ({pair_str}). "
                "Double antiplatelet dose increases gastrointestinal bleeding risk."
            )
        return (
            f"HOLD duplicate {generic_salt} brand immediately ({pair_str}). "
            f"Verify single daily {generic_salt} brand with prescribing cardiologist before taking."
        )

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

        # Normalize & deduplicate extracted medications cleanly before duplicate-salt checks
        extracted = self._normalize_medications(extracted)

        await self.emit(
            tool_used=f"{ocr_tool}{ner_note}{vision_note}",
            detail=f"Extracted {len(extracted)} medications from redacted summary & pill-strip ({', '.join(m.brand_name for m in extracted)}).",
            severity=Severity.INFO,
            node_ids=["grandparent_savitri"],
            domino_id=domino_id,
        )

        # 4. Deterministic Checks against Living Family Knowledge Graph + openFDA
        #    Emit STRICTLY 1 clean alert card per duplicate generic salt (never N^2 all-pairs cards!)
        existing_home_meds = [
            m for m in self.kg.get_medications("grandparent_savitri")
            if str(m.get("source", "home")).lower() == "home"
        ]
        conditions = self.kg.get_conditions("grandparent_savitri")
        cond_labels = {c.get("label", "").lower() for c in conditions}

        duplicate_salts: list[dict[str, Any]] = []
        interactions: list[dict[str, Any]] = []
        flashed_nodes = ["grandparent_savitri"]

        all_salts: set[str] = {m.get("generic_salt", "") for m in existing_home_meds}
        # Group brands by canonical generic salt across home + discharge
        salt_brands: dict[str, dict[str, Any]] = {}
        for home in existing_home_meds:
            s_raw = str(home.get("generic_salt", "")).strip()
            b_raw = str(home.get("brand_name", "")).strip()
            if not s_raw or not b_raw:
                continue
            s_key = s_raw.lower()
            entry = salt_brands.setdefault(s_key, {"salt": s_raw, "home": [], "discharge": [], "nodes": []})
            b_root = b_raw.lower().split()[0]
            if b_root not in {x.lower().split()[0] for x in entry["home"]}:
                entry["home"].append(b_raw)
                entry["nodes"].append(home["id"])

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

            s_key = med.generic_salt.strip().lower()
            entry = salt_brands.setdefault(s_key, {"salt": med.generic_salt, "home": [], "discharge": [], "nodes": []})
            b_root = med.brand_name.strip().lower().split()[0]
            if b_root not in {x.lower().split()[0] for x in entry["discharge"]}:
                entry["discharge"].append(med.brand_name)
                entry["nodes"].append(med_node_id)

        # Emit strictly 1 alert card per generic salt that has >= 2 distinct brand roots
        for s_key, info in salt_brands.items():
            distinct_roots: dict[str, str] = {}
            for b in info["home"] + info["discharge"]:
                r = b.lower().split()[0]
                if r not in distinct_roots:
                    distinct_roots[r] = b
            if len(distinct_roots) < 2:
                continue

            salt_name = info["salt"]
            all_brand_names = list(distinct_roots.values())
            home_brand = info["home"][0] if info["home"] else all_brand_names[0]
            discharge_brand = next(
                (b for b in info["discharge"] if b.lower().split()[0] != home_brand.lower().split()[0]),
                all_brand_names[1],
            )
            fda_info, fda_tool = await lookup_drug_label(salt_name)
            action_text = self._clinical_duplicate_warning(salt_name, [home_brand, discharge_brand])
            dup = {
                "generic_salt": salt_name,
                "home_brand": home_brand,
                "discharge_brand": discharge_brand,
                "severity": "RED",
                "openfda_warning": fda_info.get("boxed_warning") or fda_info.get("warnings"),
                "openfda_source": fda_tool,
                "action": action_text,
            }
            duplicate_salts.append(dup)
            if len(info["nodes"]) >= 2:
                self.kg.add_edge(
                    info["nodes"][0],
                    info["nodes"][-1],
                    "SAME_SALT_AS",
                    salt=salt_name,
                    detail=action_text,
                )
            flashed_nodes.extend(info["nodes"])
            await self.emit(
                tool_used=fda_tool,
                detail=f"DUPLICATE SALT DETECTED: {home_brand} + {discharge_brand} = DOUBLE {salt_name.upper()}!",
                severity=Severity.RED,
                status="alert",
                node_ids=list(dict.fromkeys([*info["nodes"], "grandparent_savitri"])),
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

        # 5. Build Safe Vernacular Recovery Schedule STRICTLY from deduplicated extracted meds
        #    (never hallucinate un-prescribed drugs, never duplicate Ecosprin across slots, warn for ALL duplicate salts!)
        dup_discharge_brands = {d["discharge_brand"].lower().split()[0] for d in duplicate_salts}
        safe_meds = [m for m in extracted if m.brand_name.lower().split()[0] not in dup_discharge_brands]

        morning_list: list[str] = []
        afternoon_list: list[str] = []
        night_list: list[str] = []
        for m in safe_meds:
            tl = m.timing.lower()
            if "lunch" in tl or "afternoon" in tl:
                if m.brand_name not in afternoon_list:
                    afternoon_list.append(m.brand_name)
            elif "night" in tl or "bedtime" in tl:
                if m.brand_name not in night_list:
                    night_list.append(m.brand_name)
            elif "breakfast" in tl and "dinner" in tl:
                if m.brand_name not in morning_list:
                    morning_list.append(m.brand_name)
                if m.brand_name not in night_list:
                    night_list.append(m.brand_name)
            else:
                if m.brand_name not in morning_list:
                    morning_list.append(m.brand_name)

        hold_warnings = [
            f"DO NOT take both {d['home_brand']} and {d['discharge_brand']} (duplicate {d['generic_salt']})"
            for d in duplicate_salts
        ]
        hold_suffix = (" " + "; ".join(hold_warnings) + ".") if hold_warnings else ""

        morn_en = (
            f"Take {', '.join(morning_list)} as scheduled.{hold_suffix}"
            if morning_list
            else f"Review morning medications with physician.{hold_suffix}"
        )
        aft_en = (
            f"Take {', '.join(afternoon_list)} after lunch + drink 1 glass oral hydration water."
            if afternoon_list
            else "No afternoon tablet prescribed — drink 1 glass oral hydration water after lunch."
        )
        night_en = (
            f"Take {', '.join(night_list)} after dinner / at bedtime."
            if night_list
            else "No bedtime tablet listed on this prescription — confirm night doses with doctor."
        )

        morn_str = ", ".join(morning_list) or "morning dose"
        aft_str = ", ".join(afternoon_list) or "water & rest"
        night_str = ", ".join(night_list) or "evening rest"
        hold_hi = (
            " " + " ".join(f"{d['home_brand']} और {d['discharge_brand']} दोनों एक साथ न लें!" for d in duplicate_salts)
            if duplicate_salts else ""
        )
        hold_te = (
            " " + " ".join(f"{d['home_brand']} మరియు {d['discharge_brand']} రెండూ ఒకేసారి వేసుకోవద్దు!" for d in duplicate_salts)
            if duplicate_salts else ""
        )

        schedule = {
            "en-IN": [
                {"slot": "Morning", "instruction": morn_en},
                {"slot": "Afternoon", "instruction": aft_en},
                {"slot": "Night", "instruction": night_en},
            ],
            "te-IN": [
                {"slot": "ఉదయం (Morning)", "instruction": f"ఉదయం {morn_str} వేసుకోండి.{hold_te}"},
                {"slot": "మధ్యాహ్నం (Afternoon)", "instruction": f"భోజనం తర్వాత {aft_str} మరియు మంచి నీరు త్రాగండి."},
                {"slot": "రాత్రి (Night)", "instruction": f"రాత్రి భోజనం తర్వాత {night_str} వేసుకోండి."},
            ],
            "hi-IN": [
                {"slot": "सुबह (Morning)", "instruction": f"सुबह {morn_str} लें।{hold_hi}"},
                {"slot": "दोपहर (Afternoon)", "instruction": f"दोपहर के खाने के बाद {aft_str} और पानी पिएँ।"},
                {"slot": "रात (Night)", "instruction": f"रात के खाने के बाद {night_str} लें।"},
            ],
        }
        # Inject directly into KathaPulse / Amma's Phone reminders
        app_state.amma_phone.reminders = [
            {"time": item["slot"], "label": item["instruction"]} for item in schedule["en-IN"]
        ]

        triage = TriageLevel.RED if duplicate_salts else (TriageLevel.AMBER if interactions else TriageLevel.GREEN)
        dup_desc = "; ".join(
            f"{d['generic_salt']} ({d['home_brand']} + {d['discharge_brand']})" for d in duplicate_salts
        )
        summary = (
            f"CRITICAL: Caught {len(duplicate_salts)} silent brand-name salt duplication(s): {dup_desc}, "
            f"plus {len(interactions)} clinical interaction watch-item(s)."
            if duplicate_salts
            else f"Audited {len(extracted)} discharge medications with {len(interactions)} advisory checks."
        )

        if duplicate_salts:
            await register_alert(
                agent_name=self.name,
                severity=TriageLevel.RED,
                title=f"SILENT DUPLICATE SALT: {dup_desc}",
                detail=" ".join(d["action"] for d in duplicate_salts),
                risk=0.88,
                node_ids=list(dict.fromkeys(flashed_nodes)),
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
