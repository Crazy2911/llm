from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.cognitive.forecast import forecast_cognitive_trajectory
from app.config import BACKEND_ROOT, REPO_ROOT
from app.graph.seed import app_state, seed_initial_state
from app.main import app
from app.orchestrator.strands_runtime import get_orchestrator_status
from tests.test_voice_story import _make_5sec_wav


def test_cloudrun_health_and_zero_cost_models_matrix():
    client = TestClient(app)

    h = client.get("/health")
    assert h.status_code == 200
    assert h.json() == {"status": "ok"}

    mh = client.get("/api/system/health-models")
    assert mh.status_code == 200
    data = mh.json()
    assert len(data["models"]) >= 12
    assert data["session_cost_usd"] == 0.0
    assert data["budget_soft_cap_usd"] == 0.0
    assert data["ffmpeg_available"] is True

    orch = get_orchestrator_status()
    assert orch["zero_aws"] is True
    assert orch["mcp_tools_count"] == 4

    # Confirm zero retired model IDs and zero AWS imports
    for path in [
        REPO_ROOT / ".env.example",
        *list((BACKEND_ROOT / "app").rglob("*.py")),
        *list((BACKEND_ROOT / "agents").rglob("*.py")),
    ]:
        txt = path.read_text(encoding="utf-8").lower()
        assert "nova-canvas" not in txt, f"Retired nova-canvas in {path}"
        assert "nova-reel" not in txt, f"Retired nova-reel in {path}"
        assert "claude-3-5-sonnet" not in txt, f"Retired claude-3-5-sonnet in {path}"
        assert "import boto3" not in txt, f"AWS boto3 import in {path}"


@pytest.mark.asyncio
async def test_ffmpeg_cinema_movie_muxed_with_real_voice_and_6mo_forecast():
    await seed_initial_state()
    client = TestClient(app)

    # 1. Verify 6-month cognitive forecast curve with confidence bands
    fc = forecast_cognitive_trajectory(app_state.assessments, horizon_months=6)
    assert len(fc["points"]) == 6
    assert all("upper_95" in p and "lower_95" in p and "z_forecast" in p for p in fc["points"])

    # 2. Upload 5s real Grandma voice -> automatically builds FFmpeg Hybrid MP4 ($0 cost!)
    wav_bytes = _make_5sec_wav()
    resp = client.post(
        "/api/kathapulse/story-audio",
        files={"audio": ("amma_cinema_5s.wav", wav_bytes, "audio/wav")},
        data={
            "title": "Twilight River Lanterns",
            "transcript": "Golden lanterns floated across the Krishna river under a soft crescent moon. Goodnight Aarav!",
            "language": "en-IN",
            "duration_sec": "5.0",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    movie_url = body.get("movie_url")
    assert movie_url and movie_url.startswith("/api/media/movies/")
    assert movie_url.endswith(".mp4")

    # 3. Verify MP4 streams cleanly with video/mp4 + Accept-Ranges
    mv_resp = client.get(movie_url)
    assert mv_resp.status_code == 200
    assert "video/mp4" in mv_resp.headers.get("content-type", "")
    assert mv_resp.headers.get("accept-ranges") == "bytes"
    assert len(mv_resp.content) > 20000

    # 4. Verify explicit cinema endpoint runs via FastAPI BackgroundTasks & exposes both status routes
    cin = client.post(
        "/api/cinema/generate",
        json={"story_id": body["story_id"], "mode": "hybrid", "duration": "5s", "async_render": True},
    )
    assert cin.status_code == 200
    c_body = cin.json()
    assert c_body["estimated_cost_usd"] == 0.0
    assert c_body["status"] in ("queued", "running", "completed")
    assert c_body["status_url"] == f"/api/cinema/status/{c_body['job_id']}"

    st = client.get(c_body["status_url"])
    assert st.status_code == 200
    assert st.json()["status"] == "completed"
    assert st.json()["movie_url"].endswith(".mp4")

    st_alias = client.get(f"/api/kathapulse/jobs/{c_body['job_id']}")
    assert st_alias.status_code == 200
    assert st_alias.json()["status"] == "completed"
