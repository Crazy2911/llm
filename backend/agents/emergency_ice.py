from __future__ import annotations

import json
import re
from typing import Any, Optional

from agents.kutumbvault import kutumbvault_agent
from agents.smritiguard import smritiguard_agent
from db.sqlite_store import sqlite_store
from rag.engine import rag_engine


class EmergencyICEAgent:
    """Module 11: Golden Hour Emergency ICE Card + Post-Fall First-Aid RAG Triage."""

    async def get_ice_card(
        self,
        *,
        family_id: str,
        member: dict[str, Any],
        caregivers: list[dict[str, Any]],
        parent_name: str = "Primary Caregiver",
        is_demo: bool = True,
    ) -> dict[str, Any]:
        member_id = str(member.get("id", ""))
        meds = sqlite_store.list_medications(family_id, member_id)
        if not meds:
            meds = sqlite_store.list_medications(family_id)

        vault = kutumbvault_agent.get_expiries_and_radar(family_id=family_id)
        health_policy = next(
            (v for v in vault.get("items", []) if "health" in str(v.get("category", "")).lower() or "insurance" in str(v.get("category", "")).lower()),
            None,
        )
        tpa_policy_id = ""
        if health_policy:
            m_tpa = re.search(r"TPA\s*ID[:\s-]*([A-Z0-9-]+)", str(health_policy.get("summary", "")), re.I)
            tpa_policy_id = f"{health_policy.get('policy_number', '')} ({health_policy.get('provider', '')})" + (
                f" · TPA {m_tpa.group(1)}" if m_tpa else ""
            )

        smriti = await smritiguard_agent.get_caregiver_alerts(family_id=family_id, member_id=member_id)
        has_memory_flag = bool(smriti.get("has_memory_care_flag"))

        # Deduplicate critical meds cleanly so UI never renders duplicate medication pills
        critical_meds = list(dict.fromkeys(
            f"{m['brand_name']} ({m['generic_salt']})" for m in meds
        ))
        on_blood_thinner = any(
            any(bt in f"{m['brand_name']} {m['generic_salt']}".lower() for bt in ("aspirin", "ecosprin", "clopidogrel", "warfarin", "apixaban"))
            for m in meds
        )

        contacts = [
            {"name": c.get("name", ""), "role": c.get("role", ""), "phone": c.get("phone", "")}
            for c in caregivers
        ]

        safe_return_qr = {
            "banner": "Memory Impairment — Safe-Return QR" if has_memory_flag else "Family Emergency ICE QR",
            "member": member.get("name", "Family Member"),
            "city": f"{member.get('city', '')}, {member.get('state', '')}".strip(", "),
            "blood_group": member.get("blood_group") or "O+",
            "emergency_contact": f"{parent_name} ({contacts[0]['phone'] if contacts else 'Call 108 / 112'})",
            "allergies": member.get("allergens") or [],
            "memory_care_alert": has_memory_flag,
        }

        return {
            "family_id": family_id,
            "member_id": member_id,
            "member_name": member.get("name", "Family Member"),
            "age": member.get("age", 0),
            "gender": member.get("gender", ""),
            "blood_group": member.get("blood_group") or "O+",
            "city": member.get("city", ""),
            "state": member.get("state", ""),
            "conditions": member.get("conditions") or [],
            "allergies": member.get("allergens") or [],
            "critical_medications": critical_meds,
            "anticoagulant_bleeding_alert": on_blood_thinner,
            "tpa_policy_id": tpa_policy_id or "No health policy uploaded to KutumbVault yet",
            "emergency_contacts": contacts,
            "memory_impairment_banner": (
                "Memory Impairment — Safe-Return QR Active (Show calmly; call caregiver immediately)"
                if has_memory_flag
                else None
            ),
            "safe_return_qr_text": json.dumps(safe_return_qr, ensure_ascii=False),
            "safe_return_qr": safe_return_qr,
            "is_demo": is_demo,
        }

    async def run_first_aid_triage(
        self,
        *,
        family_id: str,
        member_id: str,
        incident_type: str = "elder_fall",
        symptoms: str = "Fall detected on floor, possible head bump or hip pain",
    ) -> dict[str, Any]:
        meds = sqlite_store.list_medications(family_id, member_id)
        if not meds:
            meds = sqlite_store.list_medications(family_id)
        med_str = ", ".join(f"{m['brand_name']} ({m['generic_salt']})" for m in meds) or "No active medications recorded"
        q = (
            f"Emergency first-aid triage checklist for {incident_type}: {symptoms}. "
            f"Patient active medications: {med_str}. Check anticoagulant bleeding warning, stabilization, and Golden Hour steps."
        )
        rag_res = await rag_engine.query(
            q,
            family_id=family_id,
            corpus_types=["first_aid", "medical_drugs", "prescription"],
        )
        from app.events import event_bus
        from app.schemas import Severity

        await event_bus.publish(
            agent_name="EmergencyICE",
            tool_used="EmergencyICE ➔ KutumbVault & DoseGuard",
            detail=(
                f"Ran Golden Hour First-Aid Triage ({incident_type}) cross-checking "
                f"{len(meds)} active medication(s) & ICMR/Red Cross checklist."
            ),
            severity=Severity.AMBER,
            family_id=family_id,
            target_agent="KutumbVault",
            model_tier="rag:first-aid",
        )
        return {
            "incident_type": incident_type,
            "symptoms": symptoms,
            "active_medications_checked": [f"{m['brand_name']} ({m['generic_salt']})" for m in meds],
            "rag_grounding": rag_res.model_dump(),
        }


emergency_ice_agent = EmergencyICEAgent()
