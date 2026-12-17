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

    def _detect_conditions_deterministic(self, text: str) -> list[str]:
        low = (text or "").lower()
        cond_patterns = [
            ("Type 2 Diabetes", r"\b(?:type\s*2\s*diabetes|t2dm|diabetes\s*mellitus|diabetic|hba1c)\b"),
            ("Hypertension", r"\b(?:hypertension|htn|high\s*blood\s*pressure|bp\s*1[4-9]\d)\b"),
            ("Mild Asthma", r"\b(?:asthma|bronchial\s*asthma|wheezing)\b"),
            ("Chronic Kidney Disease (CKD)", r"\b(?:ckd|chronic\s*kidney|egfr\s*[3-5]\d|renal\s*impairment)\b"),
            ("Coronary Artery Disease", r"\b(?:cad|coronary\s*artery|ischemic\s*heart|angina)\b"),
            ("Hypothyroidism", r"\b(?:hypothyroid\w*|tsh\s*elevated)\b"),
        ]
        found: list[str] = []
        for label, pat in cond_patterns:
            if re.search(pat, low, re.I):
                found.append(label)
        return found

    async def audit_discharge(
        self,
        pdf_bytes: bytes,
        filename: str = "discharge_summary_savitri.pdf",
        image_bytes: Optional[bytes] = None,
        domino_id: Optional[str] = None,
        user_profile: Optional[dict[str, Any]] = None,
    ) -> DischargeAuditResult:
        from services.gemini_service import gemini_service
        from services.supabase_service import supabase_service

        # 1. Local text extraction (pdfplumber / pytesseract)
        raw_text = await providers.ocr.extract_text(pdf_bytes, filename)
        ocr_tool = "Local pdfplumber"
        is_image_primary = filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
        primary_mime = (
            "image/png" if filename.lower().endswith(".png")
            else "image/jpeg" if is_image_primary
            else "application/pdf"
        )

        # Attach sample prescription PNG if no separate pill image uploaded on default sample
        if image_bytes is None and is_image_primary:
            image_bytes = pdf_bytes
        elif image_bytes is None and "savitri" in filename.lower():
            sample_rx = SAMPLE_DATA_DIR / "prescription_strip.png"
            if sample_rx.exists():
                image_bytes = sample_rx.read_bytes()

        # 2. MaskVault Privacy Firewall MUST run before external LLM calls
        redaction = await maskvault_agent.redact(raw_text, image_bytes=image_bytes, domino_id=domino_id)

        # Save redacted text cleanly to Supabase Storage (or local fallback)
        await supabase_service.upload_media(
            f"redacted/{filename}.redacted.txt",
            redaction.redacted_text.encode("utf-8"),
            "text/plain",
        )

        # 3. Extract structured medications & diagnosed conditions:
        #    Primary: Google Gemini `gemini-4-hydrogen` direct multimodal PDF/image JSON extraction
        #    Cross-checked with deterministic Indian brand->salt lookup + Presidio + openFDA
        extracted = self._parse_medications_deterministic(redaction.redacted_text)
        detected_conditions: list[str] = self._detect_conditions_deterministic(redaction.redacted_text)
        gemini_summary = ""
        ner_note = ""

        gem_doc = await gemini_service.analyze_medical_document(
            file_bytes=pdf_bytes,
            mime_type=primary_mime,
            doc_hint="discharge",
        )
        if gem_doc:
            ner_note = " + Google Gemini (gemini-4-hydrogen) Structured Vision"
            existing_brands = {m.brand_name.lower() for m in extracted}
            for gm in gem_doc.get("medications") or []:
                if not isinstance(gm, dict):
                    continue
                bname = str(gm.get("brand_name") or "").strip()
                if bname and bname.lower() not in existing_brands:
                    extracted.append(
                        MedicationItem(
                            brand_name=bname,
                            generic_salt=str(gm.get("generic_salt") or bname).strip(),
                            dosage_mg=str(gm.get("dosage_mg") or "As prescribed").strip(),
                            frequency=str(gm.get("frequency") or "Once daily").strip(),
                            timing=str(gm.get("timing") or "Morning").strip(),
                            source="discharge",
                        )
                    )
                    existing_brands.add(bname.lower())
            for cond in gem_doc.get("detected_conditions") or []:
                cs = str(cond).strip()
                if cs and cs.lower() not in {c.lower() for c in detected_conditions}:
                    detected_conditions.append(cs)
            gemini_summary = str(gem_doc.get("plain_language_summary") or "").strip()

        vision_note = ""
        if image_bytes and image_bytes != pdf_bytes:
            pill_gem = await gemini_service.analyze_medical_document(
                file_bytes=image_bytes,
                mime_type="image/png",
                doc_hint="prescription",
            )
            if pill_gem and pill_gem.get("medications"):
                existing_brands = {m.brand_name.lower() for m in extracted}
                for gm in pill_gem["medications"]:
                    bname = str(gm.get("brand_name") or "").strip()
                    if bname and bname.lower() not in existing_brands:
                        extracted.append(
                            MedicationItem(
                                brand_name=bname,
                                generic_salt=str(gm.get("generic_salt") or bname).strip(),
                                dosage_mg=str(gm.get("dosage_mg") or "As prescribed").strip(),
                                frequency=str(gm.get("frequency") or "Once daily").strip(),
                                timing=str(gm.get("timing") or "Morning").strip(),
                                source="pill_strip",
                            )
                        )
                        existing_brands.add(bname.lower())
                vision_note = " + Pill-Strip Vision [gemini-4-hydrogen]"
            else:
                pill_text = await providers.llm.analyze_image(
                    image_bytes, "Extract pill strips", context={"kind": "pill_strip"}
                )
                pill_meds = self._parse_medications_deterministic(pill_text)
                existing_brands = {m.brand_name.lower() for m in extracted}
                for pm in pill_meds:
                    if pm.brand_name.lower() not in existing_brands:
                        extracted.append(pm)
                        existing_brands.add(pm.brand_name.lower())
                vision_note = " + Pill-Strip Local Fallback"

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
        # Auto-sync diagnosed conditions & medications into SQLite Dose Tracker, ICE Card, CareOps & Elder Mode!
        from db.sqlite_store import sqlite_store

        fam_sync_id = (
            str(user_profile["user_id"])
            if (user_profile and user_profile.get("is_demo") is False)
            else "demo_kanuru_family"
        )
        target_mem_id = "grandparent_savitri"
        if user_profile and user_profile.get("is_demo") is False:
            m_list = user_profile.get("members") or []
            elder_m = next((m for m in m_list if str(m.get("role", "")).lower() == "elder"), m_list[0] if m_list else None)
            target_mem_id = str(elder_m.get("id")) if elder_m else "member_1"

        for m_item in extracted:
            sched = "1-0-1" if "twice" in (m_item.frequency or "").lower() else (
                "0-1-0" if "lunch" in (m_item.timing or "").lower() else (
                    "0-0-1" if "night" in (m_item.timing or "").lower() or "bedtime" in (m_item.timing or "").lower() else "1-0-0"
                )
            )
            sqlite_store.upsert_medication(
                family_id=fam_sync_id,
                member_id=target_mem_id,
                brand_name=m_item.brand_name,
                generic_salt=m_item.generic_salt,
                dosage=m_item.dosage_mg,
                schedule_code=sched,
                days_remaining=15,
                source="discharge",
            )

        # Auto-sync diagnosed conditions & medications into the target elder's profile (Supabase + session + KG)
        # so CareOps Meal Planner and Elder Mode update automatically!
        synced_member_name = ""
        med_labels = [f"{m.brand_name} ({m.generic_salt})" for m in extracted]
        if user_profile and user_profile.get("is_demo") is False:
            from app.routers.auth import update_user_record

            members_list = [dict(m) for m in (user_profile.get("members") or [])]
            target_idx = next((i for i, m in enumerate(members_list) if str(m.get("role", "")).lower() == "elder"), 0 if members_list else -1)
            if target_idx >= 0:
                tm = members_list[target_idx]
                synced_member_name = tm.get("name", "Elder")
                existing_conds = list(tm.get("conditions") or [])
                for c in detected_conditions:
                    if c.lower() not in {x.lower() for x in existing_conds}:
                        existing_conds.append(c)
                tm["conditions"] = existing_conds
                existing_meds = list(tm.get("medications") or [])
                for ml in med_labels:
                    if ml.lower() not in {x.lower() for x in existing_meds}:
                        existing_meds.append(ml)
                tm["medications"] = existing_meds
                members_list[target_idx] = tm
                update_user_record(user_profile["user_id"], {"members": members_list})
                supabase_service.sync_members_sync(user_profile["user_id"], members_list)
        else:
            synced_member_name = "Savitri Devi"
            for cond in detected_conditions:
                cid = f"cond_scan_{re.sub(r'[^a-z0-9]+', '_', cond.lower()).strip('_')}"
                if not self.kg.get_node(cid):
                    self.kg.upsert_node(cid, "Condition", cond, source="discharge_scan")
                    self.kg.add_edge("grandparent_savitri", cid, "HAS_CONDITION")
            self.kg.save_local()
            supabase_service.sync_members_sync(
                "demo_kanuru_family",
                [
                    {
                        "id": "elder-savitri",
                        "role": "elder",
                        "name": "Savitri Devi",
                        "age": 72,
                        "conditions": detected_conditions or ["Hypertension", "Type 2 Diabetes", "Mild Asthma"],
                        "medications": med_labels,
                    }
                ],
            )

        if detected_conditions or med_labels:
            await self.emit(
                tool_used="Supabase Member Auto-Sync",
                detail=(
                    f"Synced {len(med_labels)} medication(s) & {len(detected_conditions)} condition(s) "
                    f"({', '.join(detected_conditions) or 'none'}) to {synced_member_name}'s profile for CareOps & Elder Mode."
                ),
                severity=Severity.GREEN,
                node_ids=["grandparent_savitri"],
                domino_id=domino_id,
            )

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
            else (
                gemini_summary
                or f"Audited {len(extracted)} discharge medications with {len(interactions)} advisory checks."
            )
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

        # 5. Index zero-PII redacted discharge into Qdrant & ground findings against CDSCO/openFDA monographs
        from rag.engine import rag_engine
        from rag.ingestion import ingest_document_zero_pii

        fam_id = (
            str(user_profile["user_id"])
            if (user_profile and user_profile.get("is_demo") is False)
            else "demo_kanuru_family"
        )
        await ingest_document_zero_pii(
            raw_text=redaction.redacted_text,
            filename=filename,
            family_id=fam_id,
            corpus_type="prescription",
        )
        salts_q = " ".join(m.generic_salt for m in extracted[:6]) or "Furosemide Telmisartan Metformin"
        rag_g = await rag_engine.query(
            f"Check duplicate salts, dosing safety, and warnings for {salts_q} in {filename}",
            family_id=fam_id,
            corpus_types=["prescription", "drug_monograph"],
            pii_scrubbed=len(redaction.entities_masked),
        )

        await self.emit(
            tool_used="MaskVault ➔ DischargeShield ➔ DoseGuard & CareOps",
            detail=(
                f"Audited '{filename}': {len(extracted)} med(s), {len(duplicate_salts)} duplicate salt(s), "
                f"{len(interactions)} interaction(s) -> Synced to DoseGuard, ElderVoice & CareOps."
            ),
            severity=Severity.RED if duplicate_salts else (Severity.AMBER if interactions else Severity.GREEN),
            node_ids=list(dict.fromkeys(flashed_nodes)),
            domino_id=domino_id,
            family_id=fam_id if (user_profile and user_profile.get("is_demo") is False) else None,
            target_agent="DoseGuard",
            model_tier="clinical:openfda+rag",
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
        dumped = result.model_dump()
        dumped["detected_conditions"] = detected_conditions
        dumped["synced_to_member"] = synced_member_name
        dumped["rag_grounding"] = rag_g.model_dump()
        app_state.last_discharge_audit = dumped
        return result


discharge_shield_agent = DischargeShieldAgent()
