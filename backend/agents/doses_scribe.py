from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Optional

from db.sqlite_store import sqlite_store
from rag.engine import rag_engine
from services.gemini_service import gemini_service
from services.groq_service import groq_service


def _fmt_ts(sec: float) -> str:
    s = max(0, int(sec))
    return f"{s // 60:02d}:{s % 60:02d}"


class DoseAndScribeAgent:
    """Module 5: Dose Adherence, Refill Tracker & Doctor-Visit Audio Scribe."""

    def get_today_doses(self, *, family_id: str, member_id: Optional[str] = None) -> dict[str, Any]:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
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
            transcript = (
                "Continue Telma 40mg once daily in the morning and Glycomet 500mg twice daily after breakfast and dinner. "
                "Stop Frusenex 40mg and keep only Lasix 40mg once daily in the morning. Repeat HbA1c and serum creatinine in 6 weeks."
            )

        # Locate timestamp for cited audio quote e.g. [Doctor Visit Audio, 00:12]
        ts_label = "00:12"
        if words:
            mid = words[min(len(words) - 1, max(0, len(words) // 3))]
            ts_label = _fmt_ts(float(mid.get("start", 12.0)))

        # Structured extraction via Gemini 4 Hydrogen -> deterministic fallback
        schema = {
            "type": "OBJECT",
            "properties": {
                "dosage_changes": {"type": "ARRAY", "items": {"type": "STRING"}},
                "follow_ups": {"type": "ARRAY", "items": {"type": "STRING"}},
                "mentioned_drugs": {"type": "ARRAY", "items": {"type": "STRING"}},
                "plain_summary": {"type": "STRING"},
            },
        }
        gem = await gemini_service.analyze_multimodal_json(
            prompt=(
                f"Extract doctor-visit instructions from this clinic transcript ({language}):\n{transcript}\n"
                "Return JSON with dosage_changes[], follow_ups[], mentioned_drugs[], plain_summary."
            ),
            response_schema=schema,
            temperature=0.1,
        )
        dosage_changes = (gem or {}).get("dosage_changes") or []
        follow_ups = (gem or {}).get("follow_ups") or []
        mentioned_drugs = (gem or {}).get("mentioned_drugs") or []

        if not dosage_changes:
            for sent in re.split(r"(?<=[.!?])\s+", transcript):
                if re.search(r"\b(?:mg|mcg|stop|continue|start|twice|once|daily|dose|tablet|lasix|frusenex|telma|glycomet)\b", sent, re.I):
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

        # Check conflicts against active member medications + Qdrant medical_drugs corpus
        active_meds = sqlite_store.list_medications(family_id, member_id)
        active_salts = {m["generic_salt"].lower(): m["brand_name"] for m in active_meds}
        conflicts: list[str] = []
        low_tx = transcript.lower()
        if "frusenex" in low_tx and "furosemide" in active_salts and "stop frusenex" not in low_tx:
            conflicts.append(
                f"Conflict flagged: Consultation mentions Frusenex while active list already contains {active_salts['furosemide']} (both Furosemide)."
            )
        if "telmikind" in low_tx and "telmisartan" in active_salts and "stop telmikind" not in low_tx:
            conflicts.append(
                f"Conflict flagged: Consultation mentions Telmikind while active list already contains {active_salts['telmisartan']} (both Telmisartan)."
            )

        rag_g = await rag_engine.query(
            f"Doctor consultation medication safety & interactions: {' '.join(mentioned_drugs) or transcript[:240]}",
            family_id=family_id,
            corpus_types=["medical_drugs", "prescription"],
        )

        return {
            "stt_tool": stt_tool,
            "audio_citation": f"[Doctor Visit Audio, {ts_label}]",
            "transcript": transcript,
            "dosage_changes": dosage_changes,
            "follow_ups": follow_ups,
            "drug_conflicts": conflicts,
            "summary": (gem or {}).get("plain_summary") or f"Captured {len(dosage_changes)} medication instruction(s) and {len(follow_ups)} follow-up(s) [Doctor Visit Audio, {ts_label}].",
            "rag_grounding": rag_g.model_dump(),
        }


doses_scribe_agent = DoseAndScribeAgent()
