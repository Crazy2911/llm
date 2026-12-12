from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.events import event_bus

router = APIRouter(prefix="/api", tags=["events"])


@router.get("/events")
async def stream_events(replay: int = 50):
    return StreamingResponse(
        event_bus.subscribe(replay=replay),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/events/history")
async def get_event_history(limit: int = 100):
    return {"events": [e.model_dump() for e in event_bus.history[-limit:]]}
