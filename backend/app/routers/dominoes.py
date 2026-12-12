from __future__ import annotations

import uuid
from fastapi import APIRouter, HTTPException

from app.graph.seed import app_state
from app.orchestrator.workflow import DOMINO_GRAPHS, run_domino_pipeline

router = APIRouter(prefix="/api/dominoes", tags=["dominoes"])


@router.post("/{domino_number}")
async def trigger_domino(domino_number: int):
    if domino_number not in DOMINO_GRAPHS:
        raise HTTPException(status_code=404, detail="Domino must be 1, 2, 3, or 4")
    domino_id = f"dom{domino_number}_{uuid.uuid4().hex[:6]}"
    result = await run_domino_pipeline(domino_number, domino_id)
    return {
        "domino_id": domino_id,
        "domino_number": domino_number,
        "result": result,
        "triage": app_state.triage.model_dump(),
        "amma_phone": app_state.amma_phone.model_dump(),
    }
