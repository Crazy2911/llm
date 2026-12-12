from __future__ import annotations

import io
import wave
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import STATE_DIR
from app.events import event_bus
from app.graph.seed import app_state, seed_initial_state
from app.main import app


def _make_5sec_wav() -> bytes:
    sr = 16000
    dur = 5.0
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    # Warm gentle harmonic envelope representing a 5-second spoken clip
    sig = 0.25 * np.sin(2 * np.pi * 220 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 1.4 * t))
    pcm = (sig * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


@pytest.mark.asyncio
async def test_grandma_real_voice_upload_stream_and_storybook_sync():
    await seed_initial_state()
    event_bus.clear()
    wav_bytes = _make_5sec_wav()

    client = TestClient(app)
    resp = client.post(
        "/api/kathapulse/story-audio",
        files={"audio": ("amma_5s.wav", wav_bytes, "audio/wav")},
        data={
            "title": "Krishna River Lanterns (Live)",
            "transcript": "Tonight I remember floating bright golden lanterns across the Krishna river for little Aarav.",
            "language": "en-IN",
            "duration_sec": "5.0",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    story_id = body["story_id"]
    assert body["has_real_voice"] is True
    assert body["recorded_audio_url"] == f"/api/kathapulse/audio/{story_id}"
    assert abs(float(body["audio_duration_sec"]) - 5.0) < 0.2

    # Verify saved on disk under backend/.state/audio/{story_id}.wav
    saved_file = STATE_DIR / "audio" / f"{story_id}.wav"
    assert saved_file.exists() and saved_file.stat().st_size == len(wav_bytes)

    # Verify Knowledge Graph Story node stores recorded_audio_url & has_real_voice
    node = app_state.kg.get_node(f"story_{story_id}")
    assert node is not None
    assert node.get("has_real_voice") is True
    assert node.get("recorded_audio_url") == f"/api/kathapulse/audio/{story_id}"

    # Verify GET streaming endpoint returns exact audio bytes with Accept-Ranges
    stream_resp = client.get(f"/api/kathapulse/audio/{story_id}")
    assert stream_resp.status_code == 200
    assert "audio/wav" in stream_resp.headers.get("content-type", "")
    assert stream_resp.headers.get("accept-ranges") == "bytes"
    assert stream_resp.content == wav_bytes

    # Verify SSE event log contains expected real-voice sync message
    assert any(
        "Saved Amma's voice memory (5.0s)" in e.detail and "Synced to Aarav's Storybook" in e.detail
        for e in event_bus.history
    )
