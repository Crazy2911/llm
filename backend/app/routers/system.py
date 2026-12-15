from __future__ import annotations

import asyncio
import shutil
import uuid
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.config import MEDIA_CACHE_DIR, STATE_DIR, settings
from app.events import event_bus
from app.graph.seed import app_state
from app.media.movie_builder import build_storybook_movie
from app.schemas import Severity
from services.cloudflare_service import cloudflare_image_service
from services.gemini_service import gemini_service
from services.groq_service import groq_service
from services.ocr_redaction_service import local_ocr_service
from services.resend_service import resend_service
from services.supabase_service import supabase_service

router = APIRouter(prefix="/api", tags=["system-and-cinema"])

_CINEMA_JOBS: dict[str, dict[str, Any]] = {}


class CinemaGenerateRequest(BaseModel):
    story_id: str
    mode: Literal["hybrid", "multi_clip"] = "hybrid"
    duration: Literal["5s", "9s"] = "5s"
    trigger_luma: bool = False
    async_render: bool = True


@router.get("/system/health-models")
async def system_health_models():
    """Live status for the $0/month Free-Frontier AI & Cloud stack."""
    gem_ready = gemini_service.is_configured
    groq_ready = groq_service.is_configured
    cf_ready = cloudflare_image_service.is_configured
    supa_ready = supabase_service.is_configured
    resend_ready = resend_service.is_configured
    tess_ready = local_ocr_service.tesseract_available
    ffmpeg_ok = shutil.which("ffmpeg") is not None

    def _st(enabled: bool, live_lbl: str = "Connected", fb_lbl: str = "Fallback") -> str:
        return live_lbl if enabled else fb_lbl

    models = [
        {
            "category": "Multimodal Vision & Reasoning",
            "model": f"Google Gemini ({settings.gemini_model})",
            "status": _st(gem_ready),
            "fallback": "Groq Llama 3.3 70B / Local Structured Engine",
        },
        {
            "category": "Dense GraphRAG Embeddings",
            "model": f"Google Gemini ({settings.gemini_embed_model}) + Qdrant + BM25 + FlashRank RRF",
            "status": "Connected",
            "fallback": "Local Qdrant + FastEmbed BGE-Small + FlashRank",
        },
        {
            "category": "Multilingual STT (TE/HI/EN)",
            "model": f"Groq ({settings.groq_whisper_model})",
            "status": _st(groq_ready),
            "fallback": "Browser Web Speech API",
        },
        {
            "category": "Fast Fallback Reasoning LLM",
            "model": f"Groq ({settings.groq_llm_model})",
            "status": _st(groq_ready),
            "fallback": "Local Deterministic Clinical Rules",
        },
        {
            "category": "Storybook Image Generation",
            "model": "Cloudflare Workers AI (@cf/black-forest-labs/flux-1-schnell)",
            "status": _st(cf_ready),
            "fallback": "Bundled 1024x576 Watercolor Themes",
        },
        {
            "category": "Neural Vernacular TTS",
            "model": "Edge-TTS (te-IN-Shruti · hi-IN-Swara · en-IN-Neerja)",
            "status": "Connected",
            "fallback": "Browser SpeechSynthesis",
        },
        {
            "category": "Offline PII OCR & Redaction",
            "model": "Local pytesseract + Microsoft Presidio + Pillow Blur",
            "status": "Connected" if tess_ready else "Fallback",
            "fallback": "Presidio + Dynamic Pixel-OCR BBox",
        },
        {
            "category": "Database & pgvector Store",
            "model": "Supabase Postgres + pgvector (7 Family Tables)",
            "status": _st(supa_ready),
            "fallback": "In-Memory / Local Dev State",
        },
        {
            "category": "Media & Voice Storage",
            "model": f"Supabase Storage ({settings.supabase_audio_bucket} · {settings.supabase_media_bucket})",
            "status": _st(supa_ready),
            "fallback": "Local Disk Stream Cache",
        },
        {
            "category": "Red-Alert Email Delivery",
            "model": "Resend Email API + Optional Telegram Webhook",
            "status": _st(bool(resend_ready or (settings.telegram_bot_token and settings.telegram_chat_id))),
            "fallback": "In-App Red Alert Banner",
        },
        {
            "category": "Live Scheme Search Grounding",
            "model": f"Google Gemini ({settings.gemini_model}) + Google Search Grounding",
            "status": _st(gem_ready),
            "fallback": "httpx + BeautifulSoup4 + State Eligibility Rules",
        },
        {
            "category": "Indian Culinary Fridge Vision",
            "model": f"Google Gemini ({settings.gemini_model}) Indian Culinary Context",
            "status": _st(gem_ready),
            "fallback": "Local Dual-Diet Allergen Engine",
        },
        {
            "category": "Acoustic Deepfake Spoof DSP",
            "model": "SciPy FFT / MFCC / Pitch-Jitter (asyncio.to_thread)",
            "status": "Connected",
            "fallback": "Deterministic Spectral Heuristics",
        },
        {
            "category": "Background Video Cinema",
            "model": "FFmpeg BackgroundTasks Ken Burns + xfade MP4",
            "status": "Connected" if ffmpeg_ok else "Fallback",
            "fallback": "Synchronized Panel Slideshow",
        },
        {
            "category": "Drug Salt & Safety Guardrails",
            "model": "openFDA + Indian Brand Lookup + Non-Diagnostic Guardrail",
            "status": "Connected",
            "fallback": "Local Indian Formulary & Policy Guard",
        },
        {
            "category": "On-Device Fall & Posture AI",
            "model": "MediaPipe Pose Landmarker (Browser WebAssembly)",
            "status": "Connected",
            "fallback": "Local Video File Pose Scanner",
        },
    ]

    return {
        "stack": "v2-kutumbos-complete ($0/month Zero-AWS)",
        "gemini_configured": gem_ready,
        "groq_configured": groq_ready,
        "cloudflare_configured": cf_ready,
        "supabase_configured": supa_ready,
        "resend_configured": resend_ready,
        "ffmpeg_available": ffmpeg_ok,
        "session_cost_usd": 0.0,
        "budget_soft_cap_usd": 0.0,
        "models": models,
    }


def _find_story_audio_file(story_session_id: str) -> Optional[Path]:
    audio_dir = STATE_DIR / "audio"
    if not audio_dir.exists():
        return None
    for ext in (".webm", ".wav", ".mp3", ".ogg", ".m4a"):
        p = audio_dir / f"{story_session_id}{ext}"
        if p.exists():
            return p
    return None


def register_cinema_job(story_id: str, mode: str = "hybrid", duration: str = "5s") -> str:
    job_id = f"cin_{uuid.uuid4().hex[:8]}"
    _CINEMA_JOBS[job_id] = {
        "job_id": job_id,
        "story_id": story_id,
        "mode": mode,
        "duration": duration,
        "estimated_cost_usd": 0.0,
        "status": "queued",
        "status_url": f"/api/cinema/status/{job_id}",
        "movie_url": None,
        "detail": "Queued for background FFmpeg Ken Burns stitching...",
    }
    return job_id


async def run_cinema_stitch_task(
    job_id: str,
    book: Any,
    mode: str = "hybrid",
    duration: str = "5s",
    panel_pngs: Optional[list[bytes]] = None,
) -> None:
    try:
        _CINEMA_JOBS[job_id]["status"] = "running"
        _CINEMA_JOBS[job_id]["detail"] = "Stitching storybook movie with FFmpeg..."
        captions = [p.caption for p in book.panels] or [book.title]
        audio_file = _find_story_audio_file(book.story_session_id)

        res = await build_storybook_movie(
            story_id=book.story_session_id,
            title=book.title,
            captions=captions,
            audio_path=audio_file,
            panel_pngs=panel_pngs,
            luma_clips=[],
            mode=mode,
            target_duration_sec=book.audio_duration_sec or (9.0 if duration == "9s" else 6.5),
            transcript=book.narration_text,
        )
        book.movie_url = res["movie_url"]
        book.movie_mode = mode
        book.movie_duration_sec = res["duration_sec"]

        # Upload finished MP4 to Supabase Storage when configured
        if supabase_service.is_configured and res.get("local_path") and Path(res["local_path"]).exists():
            supa_mp4 = await supabase_service.upload_media(
                f"movies/{book.story_session_id}.mp4",
                Path(res["local_path"]).read_bytes(),
                "video/mp4",
            )
            if supa_mp4.startswith("http"):
                book.movie_url = supa_mp4
                res["movie_url"] = supa_mp4

        _CINEMA_JOBS[job_id].update(
            {
                "status": "completed",
                "movie_url": res["movie_url"],
                "duration_sec": res["duration_sec"],
                "cached": res["cached"],
                "luma_clips_used": 0,
                "detail": f"Rendered {res['duration_sec']}s MP4 ({mode} mode, $0.00 cost).",
            }
        )
        await event_bus.publish(
            agent_name="KathaPulse Cinema",
            tool_used="FFmpeg BackgroundTasks Cinema",
            detail=(
                f"Ready: {res['duration_sec']}s bedtime movie for '{book.title}' "
                f"({'synced with real voice' if res['has_real_voice'] else 'with gentle lullaby'})."
            ),
            severity=Severity.GREEN,
            node_ids=["child_aarav", f"story_{book.story_session_id}"],
            model_tier="video:ffmpeg-free-frontier",
        )
    except Exception as exc:
        _CINEMA_JOBS[job_id].update({"status": "failed", "detail": str(exc)})


@router.post("/cinema/generate")
async def cinema_generate_movie(body: CinemaGenerateRequest, background_tasks: BackgroundTasks):
    """
    Queue FFmpeg Ken Burns storybook movie stitching inside FastAPI BackgroundTasks
    so requests return immediately with `job_id` + `status_url: /api/cinema/status/{job_id}`.
    """
    book = next(
        (b for b in app_state.storybooks if b.id == body.story_id or b.story_session_id == body.story_id),
        None,
    )
    if book is None:
        raise HTTPException(status_code=404, detail="Storybook not found")

    job_id = register_cinema_job(book.id, mode=body.mode, duration=body.duration)

    # If already cached on disk, return immediately as completed
    if book.movie_url and not body.async_render:
        _CINEMA_JOBS[job_id].update({"status": "completed", "movie_url": book.movie_url, "cached": True})
        return _CINEMA_JOBS[job_id]

    if body.async_render:
        background_tasks.add_task(run_cinema_stitch_task, job_id, book, body.mode, body.duration, None)
        return _CINEMA_JOBS[job_id]

    await run_cinema_stitch_task(job_id, book, body.mode, body.duration, None)
    return _CINEMA_JOBS[job_id]


@router.get("/media/tts/{filename}")
async def serve_tts_audio(filename: str):
    import re

    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,120}\.(mp3|wav)", filename):
        raise HTTPException(status_code=400, detail="Invalid audio filename")
    for base in (STATE_DIR / "blobs" / "tts", STATE_DIR / "media" / "tts"):
        p = base / filename
        if p.exists():
            mt = "audio/wav" if filename.endswith(".wav") else "audio/mpeg"
            return FileResponse(p, media_type=mt, headers={"Accept-Ranges": "bytes"})
    raise HTTPException(status_code=404, detail="TTS audio not found")


@router.get("/cinema/status/{job_id}")
@router.get("/cinema/job/{job_id}")
@router.get("/kathapulse/jobs/{job_id}")
async def cinema_job_status(job_id: str):
    if job_id not in _CINEMA_JOBS:
        raise HTTPException(status_code=404, detail="Cinema job not found")
    return _CINEMA_JOBS[job_id]
