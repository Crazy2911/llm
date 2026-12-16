from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.events import event_bus
from app.routers.auth import resolve_request_profile, verify_session_token

router = APIRouter(prefix="/api", tags=["events"])


def _resolve_family_id(request: Request, token: Optional[str] = None) -> Optional[str]:
    profile = verify_session_token(token) if token else None
    if profile is None:
        profile = resolve_request_profile(request)
    if profile is None:
        return None
    return str(profile.get("user_id") or "") or None


@router.get("/events")
async def stream_events(request: Request, replay: int = 50, token: Optional[str] = None):
    family_id = _resolve_family_id(request, token=token)
    return StreamingResponse(
        event_bus.subscribe(replay=replay, family_id=family_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/events/history")
async def get_event_history(request: Request, limit: int = 100, token: Optional[str] = None):
    family_id = _resolve_family_id(request, token=token)
    events = event_bus.history_for_family(family_id=family_id, limit=limit)
    return {"events": [e.model_dump() for e in events], "family_id": family_id}
