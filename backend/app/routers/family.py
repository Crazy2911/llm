from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.config import settings
from app.events import event_bus
from app.graph.seed import app_state, seed_initial_state
from app.orchestrator.triage import recompute_triage
from app.schemas import Severity

router = APIRouter(prefix="/api", tags=["family"])


class FocusModeToggle(BaseModel):
    focus_mode: bool


@router.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "KutumbOS Backend",
        "use_aws": settings.use_aws,
        "demo_resilience_mode": settings.demo_resilience_mode,
        "aws_cost_estimate_usd": round(app_state.aws_cost_estimate_usd, 4),
    }


@router.get("/family")
async def get_family_overview():
    return {
        "grandparent": app_state.kg.get_node("grandparent_savitri"),
        "child": app_state.kg.get_node("child_aarav"),
        "engineer": app_state.kg.get_node("caregiver_rahul"),
        "medications": app_state.kg.get_medications("grandparent_savitri"),
        "conditions": app_state.kg.get_conditions("grandparent_savitri"),
        "triage": app_state.triage.model_dump(),
        "amma_phone": app_state.amma_phone.model_dump(),
        "alerts_count": len(app_state.alerts),
        "storybooks_count": len(app_state.storybooks),
        "use_aws": settings.use_aws,
        "aws_cost_estimate_usd": round(app_state.aws_cost_estimate_usd, 4),
    }


@router.get("/triage")
async def get_triage():
    return app_state.triage.model_dump()


@router.post("/triage/focus-mode")
async def set_focus_mode(body: FocusModeToggle):
    app_state.triage.focus_mode = body.focus_mode
    app_state.triage.engineer_status = (
        "Production On-Call / Focus Mode" if body.focus_mode else "Available / Interactive Review"
    )
    recompute_triage()
    await event_bus.publish(
        agent_name="TriageEngine",
        tool_used="Zero-Noise Focus Guard",
        detail=f"Rahul's Focus Mode set to {'ON (AMBER suppressed)' if body.focus_mode else 'OFF (All alerts surfaced)'}.",
        severity=Severity.INFO,
        node_ids=["caregiver_rahul"],
    )
    return app_state.triage.model_dump()


@router.get("/alerts")
async def get_alerts():
    return {"alerts": [a.model_dump() for a in app_state.alerts]}


@router.get("/amma/phone")
async def get_amma_phone():
    return app_state.amma_phone.model_dump()


@router.post("/amma/clear-scam")
async def clear_amma_scam():
    app_state.amma_phone.scam_blocked = False
    app_state.amma_phone.scam_banner_text = ""
    return app_state.amma_phone.model_dump()


@router.post("/reset")
async def reset_demo_state():
    event_bus.clear()
    await seed_initial_state()
    await event_bus.publish(
        agent_name="KutumbOS Kernel",
        tool_used="Knowledge Graph Seeder",
        detail="Reset Living Family Knowledge Graph & 5-month longitudinal history to clean stage-ready baseline.",
        severity=Severity.GREEN,
        node_ids=["grandparent_savitri", "child_aarav", "caregiver_rahul"],
    )
    return {"status": "reset_complete", "triage": app_state.triage.model_dump()}
