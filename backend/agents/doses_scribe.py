from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import DATA_DIR
from app.events import event_bus
from app.graph.seed import app_state
from app.schemas import Severity
from db.sqlite_store import sqlite_store
from rag.engine import rag_engine
from services.gemini_service import gemini_service
from services.groq_service import groq_service

_BRAND_LOOKUP: dict[str, dict[str, str]] = json.loads(
    (DATA_DIR / "brand_generic_in.json").read_text(encoding="utf-8")
)


def _fmt_ts(sec: float) -> str:
    s = max(0, int(sec))
    return f"{s // 60:02d}:{s % 60:02d}"


def _parse_schedule_from_clause(clause: str) -> tuple[str, list[str]]:
    low = (clause or "").lower()
    if any(k in low for k in ("thrice", "three times", "1-1-1", "tid")):
        return "1-1-1", ["Morning", "Afternoon", "Night"]
    if any(k in low for k in ("twice", "two times", "1-0-1", "bd", "breakfast and dinner")):
        return "1-0-1", ["Morning", "Night"]
    if any(k in low for k in ("night", "bedtime", "dinner", "0-0-1", "hs")):
        return "0-0-1", ["Night"]
    if any(k in low for k in ("afternoon", "lunch", "0-1-0")):
        return "0-1-0", ["Afternoon"]
    return "1-0-0", ["Morning"]


def _extract_orders_deterministic(transcript: str) -> tuple[list[str], list[dict[str, Any]]]:
    """Deterministically parse STOP / DISCONTINUE and CONTINUE / START / INCREASE medication orders."""
    stopped: list[str] = []
    updated: list[dict[str, Any]] = []
    seen_brands: set[str] = set()

    for clause in re.split(r"(?<=[.!?;])\s+|\band\b", transcript or "", flags=re.I):
        c = clause.strip()
        if not c:
            continue
        low = c.lower()
        is_stop = bool(re.search(r"\b(?:stop|discontinue|hold|avoid|omit)\b", low))

        matched_brand = False
        for bkey, info in _BRAND_LOOKUP.items():
            m = re.search(rf"\b{re.escape(bkey)}\b", low)
            if not m:
                continue
            matched_brand = True
            after = c[m.end() : m.end() + 28]
            dm = re.search(r"(\d+(?:\.\d+)?\s?(?:mg|mcg|g))", after, re.I)
            dose = re.sub(r"\s+", "", dm.group(1)) if dm else info.get("typical_mg", "")
            full_brand = f"{bkey.title()} {dose}".strip()
            if is_stop:
                if full_brand not in stopped:
                    stopped.append(full_brand)
            else:
                if bkey not in seen_brands:
                    seen_brands.add(bkey)
                    sc, slots = _parse_schedule_from_clause(c)
                    updated.append(
                        {
                            "brand_name": full_brand,
                            "generic_salt": info.get("generic_salt", bkey.title()),
                            "dosage": dose,
                            "schedule_code": sc,
                            "slots": slots,
                        }
                    )

        # Also catch unseen brand names written as `<Word> <Number>mg` on stop/continue/start
        if not matched_brand:
            for gm in re.finditer(
                r"\b([A-Z][a-zA-Z]{2,22})\s+(\d+(?:\.\d+)?\s?(?:mg|mcg|g))\b",
                c,
            ):
                bname = gm.group(1)
                if bname.lower() in ("stop", "take", "continue", "start", "increase", "tablet", "tab"):
                    continue
                dose = re.sub(r"\s+", "", gm.group(2))
                full_brand = f"{bname} {dose}".strip()
                if is_stop:
                    if full_brand not in stopped:
                        stopped.append(full_brand)
                elif bname.lower() not in seen_brands:
                    seen_brands.add(bname.lower())
                    sc, slots = _parse_schedule_from_clause(c)
                    updated.append(
                        {
                            "brand_name": full_brand,
                            "generic_salt": bname,
                            "dosage": dose,
                            "schedule_code": sc,
                            "slots": slots,
                        }
                    )

    return stopped, updated


class DoseAndScribeAgent:
    """Module 5: Dose Adherence, Refill Tracker & Doctor-Visit Audio Scribe (Synced across DoseGuard, ICE & Elder Kiosk)."""

    def get_today_doses(self, *, family_id: str, member_id: Optional[str] = None) -> dict[str, Any]:
        from app.persona_utils import IST

        today = datetime.now(IST).strftime("%Y-%m-%d")
        meds = sqlite_store.list_medications(family_id, member_id)
        logs = sqlite_store.list_dose_logs(family_id, today)
        log_map = {(l["medication_id"], l["slot"]): l["status"] for l in logs}

        checklist: dict[str, list[dict[str, Any]]] = {"Morning": [], "Afternoon": [], "Night": []}
        refill_alerts: list[dict[str, Any]] = []

        for m in meds:
            if int(m.get("days_remaining", 14)) <= 3:
                refill_alerts.append(
                    {
                        "medication_id": m["id"],
                        "brand_name": m["brand_name"],
                        "generic_salt": m["generic_salt"],
                        "days_remaining": m["days_remaining"],
                        "message": f"Low stock: {m['brand_name']} has only {m['days_remaining']} day(s) remaining — reorder via pharmacy or PM Jan Aushadhi.",
                    }
                )
            for slot in m.get("slots") or ["Morning"]:
                bucket = slot if slot in checklist else "Morning"
                checklist[bucket].append(
                    {
                        "medication_id": m["id"],
                        "member_id": m["member_id"],
                        "brand_name": m["brand_name"],
                        "generic_salt": m["generic_salt"],
                        "dosage": m.get("dosage", ""),
                        "schedule_code": m.get("schedule_code", "1-0-0"),
                        "days_remaining": m.get("days_remaining", 14),
                        "slot": bucket,
                        "status": log_map.get((m["id"], bucket), "pending"),
                    }
                )

        total_doses = sum(len(v) for v in checklist.values())
        taken_doses = sum(1 for v in checklist.values() for item in v if item["status"] == "taken")
        return {
            "date": today,
            "family_id": family_id,
            "adherence_pct": round((taken_doses / total_doses) * 100, 1) if total_doses else 100.0,
            "total_doses": total_doses,
            "taken_doses": taken_doses,
            "checklist": checklist,
            "medications": meds,
            "refill_alerts": refill_alerts,
        }

    async def scribe_consultation(
        self,
        *,
        family_id: str,
        member_id: str,
        audio_bytes: Optional[bytes] = None,
        filename: str = "doctor_visit.webm",
        transcript_override: str = "",
        language: str = "auto",
        is_demo: bool = True,
    ) -> dict[str, Any]:
        transcript = (transcript_override or "").strip()
        words: list[dict[str, Any]] = []
        stt_tool = "Manual Transcript"

        if audio_bytes and not transcript:
            gq = await groq_service.transcribe_audio(
                audio_bytes,
                filename=filename,
                language=None if language == "auto" else language,
            )
            if gq and gq.get("transcript"):
                transcript = gq["transcript"]
                words = gq.get("words") or []
                stt_tool = f"Groq ({gq.get('model', 'whisper-large-v3-turbo')})"

        if not transcript:
            if not is_demo:
                return {
                    "status": "missing_input",
                    "error": "No consultation audio transcript detected or text notes entered. Please paste notes or upload a clearer recording.",
                    "dosage_changes": [],
                    "follow_ups": [],
                    "drug_conflicts": [],
                    "medications_updated": [],
                    "medications_stopped": [],
                }
            transcript = (
                "Continue Telma 40mg once daily in the morning and Glycomet 500mg twice daily after breakfast and dinner. "
                "Stop Frusenex 40mg and keep only Lasix 40mg once daily in the morning. Repeat HbA1c and serum creatinine in 6 weeks."
            )

        ts_label = "00:12"
        if words:
            mid = words[min(len(words) - 1, max(0, len(words) // 3))]
            ts_label = _fmt_ts(float(mid.get("start", 12.0)))

        # Structured Pydantic consultation extraction (with deterministic fallback)
        gem_ext = await gemini_service.extract_consultation_scribe(transcript=transcript, language=language)
        det_stopped, det_updated = _extract_orders_deterministic(transcript)

        stopped_list = list(gem_ext.stopped_drugs if gem_ext and gem_ext.stopped_drugs else det_stopped)
        updated_specs = (
            [m.model_dump() for m in gem_ext.updated_medications]
            if (gem_ext and gem_ext.updated_medications)
            else det_updated
        )
        dosage_changes = list(gem_ext.dosage_changes if gem_ext and gem_ext.dosage_changes else [])
        follow_ups = list(gem_ext.follow_ups if gem_ext and gem_ext.follow_ups else [])
        mentioned_drugs = list(gem_ext.mentioned_drugs if gem_ext and gem_ext.mentioned_drugs else [])

        if not dosage_changes:
            for sent in re.split(r"(?<=[.!?])\s+", transcript):
                if re.search(r"\b(?:mg|mcg|stop|continue|start|increase|twice|once|daily|dose|tablet|lasix|frusenex|telma|glycomet)\b", sent, re.I):
                    dosage_changes.append(f"{sent.strip()} [Doctor Visit Audio, {ts_label}]")
        else:
            dosage_changes = [
                c if "[Doctor Visit Audio" in c else f"{c} [Doctor Visit Audio, {ts_label}]"
                for c in dosage_changes
            ]

        if not follow_ups:
            for sent in re.split(r"(?<=[.!?])\s+", transcript):
                if re.search(r"\b(?:follow|repeat|review|week|month|test|hba1c|creatinine|visit)\b", sent, re.I):
                    follow_ups.append(f"{sent.strip()} [Doctor Visit Audio, {ts_label}]")

        # Interlink 1: Apply STOP orders & UPDATED schedules directly into SQLite Medication Tracker
        meds_stopped: list[str] = []
        for s_drug in stopped_list:
            hit = sqlite_store.deactivate_medication(family_id, member_id, s_drug)
            meds_stopped.extend(hit)
            if not hit and s_drug:
                meds_stopped.append(f"{s_drug} (marked stopped)")

        meds_updated: list[str] = []
        for spec in updated_specs:
            bname = str(spec.get("brand_name") or "").strip()
            if not bname:
                continue
            # Never re-add a drug that was explicitly ordered stopped
            if any(bname.split()[0].lower() in sd.lower() for sd in stopped_list):
                continue
            gsalt = str(spec.get("generic_salt") or bname.split()[0]).strip()
            dose = str(spec.get("dosage") or "").strip()
            sc = str(spec.get("schedule_code") or "1-0-0").strip()
            slots = list(spec.get("slots") or []) or sqlite_store._parse_schedule_slots(sc)
            # If user had a prior row matching same brand root (e.g., Glycomet 500mg), update it instead of duplicating
            prior_meds = sqlite_store.list_medications(family_id, member_id)
            root = re.sub(r"[^a-z0-9]+", "", bname.lower().split()[0])
            match_brand = next(
                (pm["brand_name"] for pm in prior_meds if re.sub(r"[^a-z0-9]+", "", pm["brand_name"].lower().split()[0]) == root),
                bname,
            )
            sqlite_store.upsert_medication(
                family_id=family_id,
                member_id=member_id,
                brand_name=match_brand,
                generic_salt=gsalt,
                dosage=dose,
                schedule_code=sc,
                slots=slots,
                days_remaining=14,
                source="doctor_scribe",
            )
            meds_updated.append(f"{match_brand} ({sc})")

        # Keep Demo Amma Phone reminders synchronized when demo active
        if is_demo:
            live_meds = sqlite_store.list_medications(family_id, member_id)
            if live_meds:
                app_state.amma_phone.reminders = [
                    {
                        "id": m["id"],
                        "time": ", ".join(m.get("slots") or ["Morning"]),
                        "label": f"{m['brand_name']} ({m.get('generic_salt', '')})",
                        "status": "scheduled",
                    }
                    for m in live_meds[:5]
                ]

        # Check remaining active conflicts after updates
        active_meds = sqlite_store.list_medications(family_id, member_id)
        active_salts: dict[str, list[str]] = {}
        for m in active_meds:
            active_salts.setdefault(m["generic_salt"].lower(), []).append(m["brand_name"])
        conflicts: list[str] = [
            f"Duplicate {salt.title()} active: {' + '.join(brands)}."
            for salt, brands in active_salts.items()
            if len(brands) > 1
        ]

        await event_bus.publish(
            agent_name="DoctorScribe",
            tool_used="DoctorScribe ➔ DoseGuard ➔ ElderVoice",
            detail=(
                f"Synced consultation orders: stopped {meds_stopped or 'none'}; "
                f"updated {meds_updated or 'no schedule changes'} -> live on DoseTracker, ICE & Elder Kiosk."
            ),
            severity=Severity.GREEN if not conflicts else Severity.AMBER,
            family_id=family_id,
            target_agent="DoseGuard",
            model_tier="scribe:gemini+sqlite",
        )

        rag_g = await rag_engine.query(
            f"Doctor consultation medication safety & interactions: {' '.join(mentioned_drugs) or transcript[:240]}",
            family_id=family_id,
            corpus_types=["medical_drugs", "prescription"],
            namespaces=["icmr_guidelines", "uploaded_docs"],
        )

        today_doses = self.get_today_doses(family_id=family_id, member_id=member_id)
        plain_sum = (
            (gem_ext.plain_summary if gem_ext and gem_ext.plain_summary else "")
            or f"Captured {len(dosage_changes)} instruction(s) and {len(follow_ups)} follow-up(s); synced {len(meds_updated)} updated & {len(meds_stopped)} stopped medication(s) [Doctor Visit Audio, {ts_label}]."
        )

        return {
            "status": "ok",
            "stt_tool": stt_tool,
            "audio_citation": f"[Doctor Visit Audio, {ts_label}]",
            "transcript": transcript,
            "dosage_changes": dosage_changes,
            "follow_ups": follow_ups,
            "medications_updated": meds_updated,
            "medications_stopped": meds_stopped,
            "today_doses": today_doses,
            "drug_conflicts": conflicts,
            "summary": plain_sum,
            "rag_grounding": rag_g.model_dump(),
        }


doses_scribe_agent = DoseAndScribeAgent()
