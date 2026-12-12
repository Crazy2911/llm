from __future__ import annotations

import pytest
from app.events import event_bus
from app.graph.seed import app_state, seed_initial_state
from app.orchestrator.workflow import run_domino_pipeline
from app.schemas import TriageLevel


@pytest.mark.asyncio
async def test_all_four_domino_pipelines_end_to_end():
    # Domino 1: Compound Life-Safety Chain
    await seed_initial_state()
    event_bus.clear()
    d1 = await run_domino_pipeline(1, "test_d1")
    assert d1["discharge_result"]["duplicate_salts"][0]["generic_salt"] == "Furosemide"
    assert d1["vayu_result"]["parent_location"]["temperature_c"] >= 40.0
    assert app_state.triage.level == TriageLevel.RED
    assert app_state.amma_phone.ringing is True
    assert any(e.agent_name == "MaskVault" for e in event_bus.history)
    assert any(e.agent_name == "DischargeShield" for e in event_bus.history)
    assert any(e.agent_name == "VayuDisaster" for e in event_bus.history)
    assert any(e.agent_name == "KathaPulse" for e in event_bus.history)

    # Domino 2: Silent Cognitive Cliff
    await seed_initial_state()
    event_bus.clear()
    d2 = await run_domino_pipeline(2, "test_d2")
    assess = d2["kathapulse_result"]["assessment"]
    assert assess["z_composite"] > 2.2
    assert assess["acute_cliff_triggered"] is True
    assert len(assess["contradictions"]) >= 1
    assert len(app_state.kg.get_edges_by_relation("CONTRADICTS")) >= 1
    assert app_state.triage.level == TriageLevel.RED

    # Domino 3: Deepfake Scam Intercept
    await seed_initial_state()
    event_bus.clear()
    d3 = await run_domino_pipeline(3, "test_d3")
    assert d3["scam_result"]["is_scam_blocked"] is True
    assert d3["scam_result"]["combined_risk"] > 75.0
    assert app_state.amma_phone.scam_blocked is True
    assert app_state.triage.level == TriageLevel.RED

    # Domino 4: Fall Escalation + Schemes + BillAudit
    await seed_initial_state()
    event_bus.clear()
    d4 = await run_domino_pipeline(4, "test_d4")
    assert d4["vision_result"]["emergency_brief_url"] is not None
    assert d4["bill_result"]["potential_savings_inr"] > 5000
    assert any(s["id"] == "scheme_pmjay_70" for s in d4["schemes_result"])
    assert app_state.triage.level == TriageLevel.RED
