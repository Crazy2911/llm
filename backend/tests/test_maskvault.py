from __future__ import annotations

import pytest
from app.agents.maskvault import maskvault_agent


@pytest.mark.asyncio
async def test_maskvault_redacts_indian_pii():
    sample = (
        "Patient: Savitri Devi Sharma, Aadhaar: 4829 7310 6542, PAN: ABZPS7291K, "
        "Phone: +91 98480 55123, Email: savitri.kanuru@example.com, ID: MRN-VJA-908412. "
        "Medication: Frusenex 40mg once daily."
    )
    res = await maskvault_agent.redact(sample)
    assert "4829 7310 6542" not in res.redacted_text
    assert "ABZPS7291K" not in res.redacted_text
    assert "98480 55123" not in res.redacted_text
    assert "MRN-VJA-908412" not in res.redacted_text
    assert "savitri.kanuru@example.com" not in res.redacted_text
    # Medication preserved for clinical audit!
    assert "Frusenex 40mg" in res.redacted_text
    etypes = {e["entity_type"] for e in res.entities_masked}
    assert {"AADHAAR_IN", "PAN_IN", "PHONE_NUMBER", "MEDICAL_ID", "EMAIL_ADDRESS"}.issubset(etypes)
