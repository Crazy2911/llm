from __future__ import annotations

import asyncio
import shutil
import uuid
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.config import MEDIA_CACHE_DIR, STATE_DIR, settings
from app.events import event_bus
from app.graph.seed import app_state
from app.media.movie_builder import build_storybook_movie
from app.orchestrator.strands_runtime import get_strands_status
from app.providers.aws.luma_ray2 import estimate_luma_cost, luma_ray2_provider
from app.schemas import Severity

router = APIRouter(prefix="/api", tags=["system-and-cinema"])

_CINEMA_JOBS: dict[str, dict[str, Any]] = {}


class CinemaGenerateRequest(BaseModel):
    story_id: str
    mode: Literal["hybrid", "multi_clip"] = "hybrid"
    duration: Literal["5s", "9s"] = "5s"
    trigger_luma: bool = False  # Credit safety guard: Luma Ray2 ONLY runs on explicit user click!


@router.get("/system/health-models")
async def system_health_models():
    """Live status & cost budget guard for all 15+ AWS & Hugging Face pretrained models."""
    aws_ready = bool(settings.use_aws and settings.aws_access_key_id and settings.aws_secret_access_key)
    hf_ready = bool(settings.hf_token)
    strands_info = get_strands_status()
    ffmpeg_ok = shutil.which("ffmpeg") is not None

    def _st(enabled: bool, live_lbl: str = "Connected", fb_lbl: str = "Fallback") -> str:
        return live_lbl if enabled else fb_lbl

    models = [
        {
            "category": "Deep Reasoning & Vision",
            "model": f"Bedrock Nova Pro ({settings.effective_nova_pro_model_id})",
            "status": _st(aws_ready),
            "fallback": "Local Structured Reasoner",
        },
        {
            "category": "Fast Router & Translate LLM",
            "model": f"Bedrock Nova Micro ({settings.effective_nova_micro_model_id})",
            "status": _st(aws_ready),
            "fallback": "Local Fast Triage & Vernacular Engine",
        },
        {
            "category": "Dense GraphRAG Embeddings",
            "model": f"Bedrock Titan Embed v2 ({settings.bedrock_embed_model_id})",
            "status": _st(aws_ready),
            "fallback": "FastEmbed BGE-Small ONNX (Local)",
        },
        {
            "category": "RAG Relevance Reranker",
            "model": f"Titan Embed v2 + Bedrock Nova Micro ({settings.effective_nova_micro_model_id})",
            "status": _st(aws_ready),
            "fallback": "FlashRank TinyBERT ONNX (Local)",
        },
        {
            "category": "Object, Label & BBox OCR",
            "model": "Amazon Rekognition (detect_labels + detect_text WORD BBox)",
            "status": _st(aws_ready),
            "fallback": "Pixel-OCR Dynamic BBox Fallback",
        },
        {
            "category": "Document & Table QA",
            "model": f"Bedrock Nova Pro Vision ({settings.effective_nova_pro_model_id}) + pdfplumber",
            "status": _st(aws_ready),
            "fallback": "pdfplumber + Deterministic Rules",
        },
        {
            "category": "Medical NER & Salt Check",
            "model": f"Bedrock Nova Pro NER + Presidio + openFDA ({settings.aws_region})",
            "status": _st(aws_ready),
            "fallback": "Presidio + Indian Brand/Salt Table + openFDA",
        },
        {
            "category": "Vernacular Voice & Translate",
            "model": f"Amazon Polly (Kajal Neural) + Nova Micro Translate (te-IN->Browser)",
            "status": _st(aws_ready),
            "fallback": "Browser Web Speech + MediaRecorder",
        },
        {
            "category": "Cloud Storage (S3)",
            "model": f"Amazon S3 ({settings.aws_s3_bucket} · {settings.aws_region})",
            "status": _st(aws_ready),
            "fallback": "Local Disk State Storage",
        },
        {
            "category": "Red Alert Delivery",
            "model": "Amazon SNS Email + Telegram Bot Webhook",
            "status": _st(bool(aws_ready or settings.effective_sns_topic_arn or (settings.telegram_bot_token and settings.telegram_chat_id))),
            "fallback": "Mission Control Live Alerting",
        },
        {
            "category": "Text-to-Image",
            "model": f"Stability Core ({settings.bedrock_image_model_id})",
            "status": _st(aws_ready),
            "fallback": "Watercolor Pillow/SVG Renderer",
        },
        {
            "category": "Image-to-Video",
            "model": f"Luma Ray2 ({settings.luma_ray2_model_id}) / FFmpeg Hybrid Cinema",
            "status": "Connected" if ffmpeg_ok else _st(aws_ready),
            "fallback": "FFmpeg 4.4 Ken Burns + xfade MP4",
        },
        {
            "category": "Safety Guardrails",
            "model": f"Bedrock Guardrails ({settings.bedrock_guardrail_id or 'Non-Diagnostic Policy Active'})",
            "status": "Connected",
            "fallback": "Local Non-Diagnostic Policy Guard",
        },
        {
            "category": "Web Grounding",
            "model": "Bedrock Nova Pro + httpx Live Govt Portal Scraper",
            "status": _st(aws_ready),
            "fallback": "httpx + BeautifulSoup4 Live Scraper",
        },
        {
            "category": "Audio Deepfake (HF)",
            "model": f"HF Inference ({settings.hf_audio_deepfake_model})",
            "status": _st(hf_ready),
            "fallback": "SciPy FFT / MFCC / Jitter Spoof DSP",
        },
        {
            "category": "Zero-Shot NLP (HF)",
            "model": f"HF Inference ({settings.hf_zero_shot_model})",
            "status": _st(hf_ready),
            "fallback": "Weighted Scam & CareOps Classifier",
        },
        {
            "category": "Time-Series Forecast",
            "model": "Chronos / Holt-Winters 6-Month Trajectory",
            "status": "Connected",
            "fallback": "Damped Holt-Winters Confidence Bands",
        },
        {
            "category": "Agent Orchestration",
            "model": f"AWS Strands SDK ({strands_info.get('version', '1.x')}) + LangGraph + FastMCP",
            "status": "Connected" if strands_info.get("installed") else "Fallback",
            "fallback": "LangGraph + FastMCP",
        },
    ]

    spent = round(float(app_state.aws_cost_estimate_usd), 4)
    return {
        "use_aws": settings.use_aws,
        "aws_region": settings.aws_region,
        "aws_credentials_configured": aws_ready,
        "hf_token_configured": hf_ready,
        "ffmpeg_available": ffmpeg_ok,
        "session_aws_cost_usd": spent,
        "budget_soft_cap_usd": settings.aws_budget_soft_cap_usd,
        "budget_remaining_usd": round(max(0.0, settings.aws_budget_soft_cap_usd - spent), 2),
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


@router.post("/cinema/generate")
async def cinema_generate_movie(body: CinemaGenerateRequest):
    """
    Generate or retrieve a cached full-length .mp4 bedtime movie synced with Grandma's voice:
      - Hybrid Cinema Mode (default): 1 Luma Ray2 intro (only if trigger_luma=True & USE_AWS=true) + Ken Burns watercolor scenes + 0.8s xfade + Grandma's real voice
      - Full Multi-Clip Mode: chains up to 3 Luma Ray2 clips when trigger_luma=True
    """
    book = next(
        (b for b in app_state.storybooks if b.id == body.story_id or b.story_session_id == body.story_id),
        None,
    )
    if book is None:
        raise HTTPException(status_code=404, detail="Storybook not found")

    job_id = f"cin_{uuid.uuid4().hex[:8]}"
    clip_count = 3 if body.mode == "multi_clip" else 1
    est_cost = estimate_luma_cost(body.duration, clip_count) if (body.trigger_luma and settings.use_aws) else 0.0

    _CINEMA_JOBS[job_id] = {
        "job_id": job_id,
        "story_id": book.id,
        "mode": body.mode,
        "duration": body.duration,
        "trigger_luma": body.trigger_luma,
        "estimated_cost_usd": est_cost,
        "status": "running",
        "movie_url": None,
        "detail": "Rendering storybook movie...",
    }

    async def _run_job() -> None:
        try:
            luma_paths: list[Path] = []
            captions = [p.caption for p in book.panels] or [book.title]
            audio_file = _find_story_audio_file(book.story_session_id)

            if body.trigger_luma and settings.use_aws:
                if app_state.aws_cost_estimate_usd + est_cost > settings.aws_budget_soft_cap_usd:
                    raise RuntimeError(
                        f"Budget soft-cap (${settings.aws_budget_soft_cap_usd:.2f}) reached — skipping paid Luma Ray2 call."
                    )
                for cidx in range(clip_count):
                    scene_prompt = (
                        f"Warm nostalgic watercolor children's bedtime storybook animation: "
                        f"{captions[cidx % len(captions)]}. Gentle golden twilight, soft cinematic motion."
                    )
                    try:
                        lres = await luma_ray2_provider.generate_clip(
                            prompt=scene_prompt,
                            duration=body.duration,
                            loop=True,
                            clip_idx=cidx,
                        )
                        luma_paths.append(Path(lres["local_path"]))
                    except Exception as exc:
                        await event_bus.publish(
                            agent_name="KathaPulse Cinema",
                            tool_used="Luma Ray2 -> FFmpeg Ken Burns Fallback",
                            detail=f"Luma Ray2 clip #{cidx + 1} fell back cleanly ({type(exc).__name__}).",
                            severity=Severity.INFO,
                            model_tier="video:fallback",
                        )
                        break

            res = await build_storybook_movie(
                story_id=book.story_session_id,
                title=book.title,
                captions=captions,
                audio_path=audio_file,
                luma_clips=luma_paths,
                mode=body.mode,
                target_duration_sec=book.audio_duration_sec or (9.0 if body.duration == "9s" else 6.5),
                transcript=book.narration_text,
            )
            book.movie_url = res["movie_url"]
            book.movie_mode = body.mode
            book.movie_duration_sec = res["duration_sec"]

            _CINEMA_JOBS[job_id].update(
                {
                    "status": "completed",
                    "movie_url": res["movie_url"],
                    "duration_sec": res["duration_sec"],
                    "cached": res["cached"],
                    "luma_clips_used": res["luma_clips_used"],
                    "detail": f"Rendered {res['duration_sec']}s MP4 ({body.mode} mode, luma_clips={res['luma_clips_used']}).",
                }
            )
            await event_bus.publish(
                agent_name="KathaPulse Cinema",
                tool_used="Luma Ray2 + FFmpeg Cinema" if res["luma_clips_used"] else "FFmpeg Ken Burns Cinema",
                detail=(
                    f"Ready: {res['duration_sec']}s bedtime movie for '{book.title}' "
                    f"({'synced with Amma real voice' if res['has_real_voice'] else 'with gentle lullaby'})."
                ),
                severity=Severity.GREEN,
                node_ids=["child_aarav", f"story_{book.story_session_id}"],
                model_tier="video:luma-ray2" if res["luma_clips_used"] else "video:ffmpeg-hybrid",
            )
        except Exception as exc:
            _CINEMA_JOBS[job_id].update({"status": "failed", "detail": str(exc)})

    # Fast local hybrid builds complete in ~4s — await directly when not running slow remote Luma Ray2!
    if not (body.trigger_luma and settings.use_aws):
        await _run_job()
    else:
        asyncio.create_task(_run_job())

    return _CINEMA_JOBS[job_id]


@router.get("/cinema/job/{job_id}")
async def cinema_job_status(job_id: str):
    if job_id not in _CINEMA_JOBS:
        raise HTTPException(status_code=404, detail="Cinema job not found")
    return _CINEMA_JOBS[job_id]
