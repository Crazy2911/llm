from __future__ import annotations

import pytest
from app.agents.dischargeshield import discharge_shield_agent
from app.config import SAMPLE_DATA_DIR
from app.graph.seed import app_state, seed_initial_state
from app.schemas import TriageLevel


@pytest.mark.asyncio
async def test_dischargeshield_catches_duplicate_furosemide():
    await seed_initial_state()
    pdf_path = SAMPLE_DATA_DIR / "discharge_summary_savitri.pdf"
    res = await discharge_shield_agent.audit_discharge(
        pdf_bytes=pdf_path.read_bytes(),
        filename=pdf_path.name,
    )
    assert res.triage == TriageLevel.RED
    assert len(res.duplicate_salts) >= 1
    assert res.duplicate_salts[0]["generic_salt"] == "Furosemide"
    assert res.redaction.before_image_b64 is not None
    assert res.redaction.after_image_b64 is not None
    # Verify red SAME_SALT_AS edge was added to NetworkX graph
    same_salt_edges = app_state.kg.get_edges_by_relation("SAME_SALT_AS")
    assert len(same_salt_edges) >= 1
