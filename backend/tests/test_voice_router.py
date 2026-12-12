from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.graph.seed import seed_initial_state
from app.main import app


@pytest.mark.asyncio
async def test_voice_intent_router_amma_trilingual_and_aarav():
    await seed_initial_state()
    client = TestClient(app)

    # Amma English: READ_MEDICINES
    r1 = client.post(
        "/api/voice/route-intent",
        json={"persona": "amma", "transcript": "Please read my medicines for today", "language": "en-IN"},
    )
    assert r1.status_code == 200
    assert r1.json()["action"] == "READ_MEDICINES"
    assert len(r1.json()["spoken_response"]) > 10

    # Amma Hindi: CHECK_WEATHER
    r2 = client.post(
        "/api/voice/route-intent",
        json={"persona": "amma", "transcript": "आज मौसम कैसा है", "language": "hi-IN"},
    )
    assert r2.status_code == 200
    assert r2.json()["action"] == "CHECK_WEATHER"
    assert "विजयवाड़ा" in r2.json()["spoken_response"]

    # Amma Telugu: RECORD_STORY
    r3 = client.post(
        "/api/voice/route-intent",
        json={"persona": "amma", "transcript": "ఆరవ్ కోసం కథ చెప్తాను", "language": "te-IN"},
    )
    assert r3.status_code == 200
    assert r3.json()["action"] == "RECORD_STORY"
    assert r3.json()["payload"]["start_recording"] is True

    # Amma SOS: CALL_HELP
    r4 = client.post(
        "/api/voice/route-intent",
        json={"persona": "amma", "transcript": "Help me call Rahul emergency", "language": "en-IN"},
    )
    assert r4.status_code == 200
    assert r4.json()["action"] == "CALL_HELP"
    assert r4.json()["payload"]["emergency_dispatched"] is True

    # Aarav: PLAY_STORY fuzzy match ("mango")
    r5 = client.post(
        "/api/voice/route-intent",
        json={"persona": "aarav", "transcript": "Play mango story please", "language": "en-IN"},
    )
    assert r5.status_code == 200
    b5 = r5.json()
    assert b5["action"] == "PLAY_STORY"
    assert "Mango" in b5["payload"]["title"]
    assert b5["payload"]["story_id"]

    # Aarav: START_KIDSFIT
    r6 = client.post(
        "/api/voice/route-intent",
        json={"persona": "aarav", "transcript": "Let's exercise now!", "language": "en-IN"},
    )
    assert r6.status_code == 200
    assert r6.json()["action"] == "START_KIDSFIT"
    assert r6.json()["payload"]["open_kidsfit"] is True
