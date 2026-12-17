from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from app.agents.base import BaseAgent
from app.cognitive.brief import generate_emergency_brief_pdf
from app.graph.seed import app_state
from app.orchestrator.triage import register_alert
from app.providers.factory import providers
from app.schemas import Severity, TriageLevel, VisionEventRequest


class VisionGuardAgent(BaseAgent):
    """Agent 5: In-Browser MediaPipe Pose Fall & Posture AI + Autonomous Escalation."""

    name = "VisionGuard"

    def __init__(self) -> None:
        self._pending_welfare_tasks: dict[str, asyncio.Task[Any]] = {}

    async def handle_pose_event(
        self,
        req: VisionEventRequest,
        auto_escalate_after_sec: int = 10,
        domino_id: Optional[str] = None,
        family_id: Optional[str] = None,
    ) -> dict[str, Any]:
        app_state.last_vision_state["mode"] = req.mode
        app_state.last_vision_state["last_event"] = req.model_dump()

        if req.event_type == "slouch_detected":
            app_state.last_vision_state["status"] = "slouch_advisory"
            await self.emit(
                tool_used="VisionGuard ➔ CareOps Posture Advisory",
                detail=(
                    f"SLOUCHING DETECTED (NOT a fall) — Torso lean {req.torso_angle_deg:.0f}° "
                    f"held {req.stillness_sec:.1f}s. Logged calm Amber posture check; Fall SOS not triggered."
                ),
                severity=Severity.AMBER,
                status="completed",
                node_ids=["grandparent_savitri"],
                domino_id=domino_id,
                family_id=family_id,
                target_agent="CareOps",
            )
            return app_state.last_vision_state

        if req.mode == "posture":
            app_state.last_vision_state["rep_count"] = req.rep_count
            app_state.last_vision_state["status"] = "posture_active"
            await self.emit(
                tool_used="VisionGuard ➔ AaravTablet Pose Coach",
                detail=(
                    f"KidsFit / Rehab Posture: Rep #{req.rep_count} | "
                    f"Feedback: {req.posture_feedback or 'Good spine alignment!'}"
                ),
                severity=Severity.GREEN,
                node_ids=["child_aarav", "grandparent_savitri"],
                domino_id=domino_id,
                family_id=family_id,
                target_agent="AaravTablet",
            )
            return app_state.last_vision_state

        if req.event_type == "possible_fall":
            welfare_id = f"welf_{uuid.uuid4().hex[:8]}"
            app_state.last_vision_state["status"] = "welfare_check_pending"
            app_state.last_vision_state["welfare_id"] = welfare_id

            await self.emit(
                tool_used="VisionGuard ➔ EmergencyICE & KathaPulse",
                detail=(
                    f"CONFIRMED FALL DETECTED — Torso angle {req.torso_angle_deg:.0f}°, "
                    f"aspect ratio {req.bbox_aspect_ratio:.2f}, hip drop {req.hip_velocity:.2f} m/s, "
                    f"floor stillness {req.stillness_sec:.1f}s."
                ),
                severity=Severity.AMBER,
                status="alert",
                node_ids=["grandparent_savitri"],
                domino_id=domino_id,
                family_id=family_id,
                target_agent="EmergencyICE",
            )

            # Trigger KathaPulse 10-second welfare voice check on Amma's Phone
            app_state.amma_phone.welfare_check_active = True
            app_state.amma_phone.welfare_countdown_sec = auto_escalate_after_sec
            app_state.amma_phone.welfare_alert_id = welfare_id
            app_state.amma_phone.ringing = True
            app_state.amma_phone.current_prompt = (
                "Amma, are you okay? Say YES or tap the green button, "
                f"or I will call Rahul and Ramesh Uncle in {auto_escalate_after_sec} seconds."
            )

            await self.emit(
                tool_used="CareOps + KathaPulse Voice Check-In",
                detail=(
                    f"Auto-initiated {auto_escalate_after_sec}-second voice welfare check on Amma's Phone: "
                    "'Amma, are you okay? Say yes or I will alert Rahul.'"
                ),
                severity=Severity.AMBER,
                node_ids=["grandparent_savitri", "caregiver_ramesh"],
                domino_id=domino_id,
            )

            if auto_escalate_after_sec > 0:
                task = asyncio.create_task(
                    self._countdown_and_escalate(welfare_id, auto_escalate_after_sec, req, domino_id)
                )
                self._pending_welfare_tasks[welfare_id] = task
            else:
                await self.escalate_fall_red(welfare_id, req, domino_id=domino_id)

            return app_state.last_vision_state

        return app_state.last_vision_state

    async def _countdown_and_escalate(
        self,
        welfare_id: str,
        delay_sec: int,
        req: VisionEventRequest,
        domino_id: Optional[str] = None,
    ) -> None:
        try:
            await asyncio.sleep(delay_sec)
            # If still active (unanswered), escalate to RED
            if app_state.amma_phone.welfare_alert_id == welfare_id and app_state.amma_phone.welfare_check_active:
                await self.escalate_fall_red(welfare_id, req, domino_id=domino_id)
        except asyncio.CancelledError:
            pass
        finally:
            self._pending_welfare_tasks.pop(welfare_id, None)

    async def escalate_fall_red(
        self,
        welfare_id: str,
        req: VisionEventRequest,
        domino_id: Optional[str] = None,
    ) -> dict[str, Any]:
        app_state.amma_phone.welfare_check_active = False
        app_state.amma_phone.welfare_countdown_sec = 0
        app_state.last_vision_state["status"] = "red_escalated"

        # Generate 1-page Emergency Medical Brief PDF
        savitri = self.kg.get_node("grandparent_savitri") or {"name": "Savitri Devi", "age": 72}
        incident = (
            f"Unanswered fall detected via MediaPipe Pose ({req.torso_angle_deg:.0f}° horizontal torso, "
            f"floor stillness {req.stillness_sec:.1f}s) at {datetime.now(timezone.utc).strftime('%H:%M UTC')}. "
            f"10-second voice welfare check went unanswered."
        )
        pdf_bytes = generate_emergency_brief_pdf(
            patient=savitri,
            medications=self.kg.get_medications("grandparent_savitri"),
            conditions=self.kg.get_conditions("grandparent_savitri"),
            incident_summary=incident,
        )
        brief_url = await providers.blob.save_blob(
            f"briefs/emergency_brief_{welfare_id}.pdf", pdf_bytes, "application/pdf"
        )
        app_state.last_vision_state["emergency_brief_url"] = brief_url

        await self.emit(
            tool_used="VisionGuard Emergency Brief Generator",
            detail="Welfare check unanswered — generated 1-page Emergency Medical Brief PDF for Dr. Srinivas Rao & Ramesh Uncle.",
            severity=Severity.RED,
            status="alert",
            node_ids=["grandparent_savitri", "caregiver_rahul", "caregiver_ramesh", "caregiver_dr_rao"],
            domino_id=domino_id,
            metadata={"brief_url": brief_url},
        )

        await register_alert(
            agent_name=self.name,
            severity=TriageLevel.RED,
            title="UNANSWERED FALL DETECTED — Emergency Brief + Neighbor Dispatch",
            detail=incident + " 1-Click Doctor Brief attached & SNS dispatched to Rahul + Ramesh Uncle.",
            risk=0.95,
            node_ids=["grandparent_savitri", "caregiver_rahul", "caregiver_ramesh"],
            domino_id=domino_id,
            action_url=brief_url,
            dispatch_sns=True,
        )
        return app_state.last_vision_state

    async def handle_welfare_response(
        self,
        responded_ok: bool = True,
        alert_id: Optional[str] = None,
        transcript: str = "Yes, I am okay",
    ) -> dict[str, Any]:
        wid = alert_id or app_state.amma_phone.welfare_alert_id
        if wid and wid in self._pending_welfare_tasks:
            self._pending_welfare_tasks[wid].cancel()
        app_state.amma_phone.welfare_check_active = False
        app_state.amma_phone.ringing = False

        if responded_ok:
            app_state.last_vision_state["status"] = "monitoring"
            await self.emit(
                tool_used="KathaPulse Voice Welfare Check",
                detail=f"Amma responded safely ('{transcript}'). Escalation cancelled — Rahul's Focus Mode undisturbed.",
                severity=Severity.GREEN,
                node_ids=["grandparent_savitri"],
            )
        else:
            await self.escalate_fall_red(
                wid or "manual",
                VisionEventRequest(event_type="possible_fall", torso_angle_deg=78.0, stillness_sec=4.0),
            )
        return app_state.last_vision_state


vision_guard_agent = VisionGuardAgent()
