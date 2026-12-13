from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.config import settings
from app.events import event_bus
from app.graph.seed import app_state, seed_initial_state
from app.orchestrator.triage import recompute_triage
from app.routers.auth import (
    CaregiverProfile,
    DEMO_FAMILY_PROFILE,
    MemberProfile,
    is_non_demo_session,
    resolve_request_profile,
    update_user_record,
)
from app.schemas import Severity
from app.session_store import get_isolated_state, save_isolated_state

router = APIRouter(prefix="/api", tags=["family"])


class FocusModeToggle(BaseModel):
    focus_mode: bool


class UpdateMembersRequest(BaseModel):
    members: list[MemberProfile]
    caregivers: Optional[list[CaregiverProfile]] = None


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
async def get_family_overview(request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        elders = [m for m in prof.get("members", []) if m.get("role") == "elder"]
        children = [m for m in prof.get("members", []) if m.get("role") == "child"]
        return {
            "is_demo": False,
            "family_name": prof["family_name"],
            "parent_name": prof["parent_name"],
            "city": prof.get("city", ""),
            "state": prof.get("state", ""),
            "living_arrangement": prof.get("living_arrangement", "co_located"),
            "members": prof.get("members", []),
            "caregivers": prof.get("caregivers", []),
            "grandparent": elders[0] if elders else None,
            "child": children[0] if children else None,
            "engineer": {"name": prof["parent_name"], "city": prof.get("city", "")},
            "medications": iso.get("medications", []),
            "conditions": [c for m in prof.get("members", []) for c in m.get("conditions", [])],
            "triage": iso["triage"],
            "amma_phone": iso["amma_phone"],
            "alerts_count": len(iso.get("alerts", [])),
            "storybooks_count": len(iso.get("stories", [])),
            "use_aws": settings.use_aws,
            "aws_cost_estimate_usd": round(app_state.aws_cost_estimate_usd, 4),
        }

    # Demo mode (is_demo == True or unauthenticated demo preview)
    demo_prof = prof if (prof and prof.get("is_demo")) else DEMO_FAMILY_PROFILE
    return {
        "is_demo": True,
        "family_name": demo_prof["family_name"],
        "parent_name": demo_prof["parent_name"],
        "city": demo_prof.get("city", "Bengaluru"),
        "state": demo_prof.get("state", "Karnataka"),
        "living_arrangement": demo_prof.get("living_arrangement", "remote"),
        "members": demo_prof.get("members", DEMO_FAMILY_PROFILE["members"]),
        "caregivers": demo_prof.get("caregivers", DEMO_FAMILY_PROFILE["caregivers"]),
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


@router.patch("/family/members")
async def patch_family_members(body: UpdateMembersRequest, request: Request):
    """Update members[] (allergens, conditions, age, city, state) and optional caregivers[] for active family."""
    prof = resolve_request_profile(request)
    target_email = prof["email"] if prof else DEMO_FAMILY_PROFILE["email"]
    updates: dict[str, Any] = {"members": [m.model_dump() for m in body.members]}
    if body.caregivers is not None:
        updates["caregivers"] = [c.model_dump() for c in body.caregivers[:5]]

    updated = update_user_record(target_email, updates)
    if not updated:
        raise HTTPException(status_code=404, detail="Family profile not found.")

    # If demo profile updated, also keep Knowledge Graph nodes in sync for Savitri/Aarav
    if updated.get("is_demo"):
        for m in updated.get("members", []):
            if m.get("id") == "child_aarav":
                app_state.kg.upsert_node(
                    "child_aarav",
                    "Child",
                    m.get("name", "Aarav"),
                    allergies=m.get("allergens", []),
                )
            elif m.get("id") == "grandparent_savitri":
                app_state.kg.upsert_node(
                    "grandparent_savitri",
                    "Grandparent",
                    m.get("name", "Savitri Devi"),
                    diet_restrictions=m.get("conditions", []),
                )

    return {"profile": updated, "members": updated["members"], "caregivers": updated["caregivers"]}


@router.get("/triage")
async def get_triage(request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        return get_isolated_state(prof)["triage"]
    return app_state.triage.model_dump()


@router.post("/triage/focus-mode")
async def set_focus_mode(body: FocusModeToggle, request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        iso["triage"]["focus_mode"] = body.focus_mode
        iso["triage"]["engineer_status"] = (
            "Quiet Work Mode On" if body.focus_mode else "All Updates On"
        )
        save_isolated_state(prof["user_id"], iso)
        return iso["triage"]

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
async def get_alerts(request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        return {"alerts": get_isolated_state(prof).get("alerts", [])}
    return {"alerts": [a.model_dump() for a in app_state.alerts]}


@router.get("/amma/phone")
async def get_amma_phone(request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        return get_isolated_state(prof)["amma_phone"]
    return app_state.amma_phone.model_dump()


@router.post("/amma/clear-scam")
async def clear_amma_scam(request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        iso["amma_phone"]["scam_blocked"] = False
        iso["amma_phone"]["scam_banner_text"] = ""
        save_isolated_state(prof["user_id"], iso)
        return iso["amma_phone"]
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
