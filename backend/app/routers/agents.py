from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.agents.careops import careops_agent
from app.agents.dischargeshield import discharge_shield_agent
from app.agents.kathapulse import kathapulse_agent
from app.agents.kavachscam import kavach_scam_agent
from app.agents.maskvault import maskvault_agent
from app.agents.sarkarihaq import sarkari_haq_agent
from app.agents.vayudisaster import vayu_disaster_agent
from app.agents.visionguard import vision_guard_agent
from app.cognitive.baseline import compute_slow_drift_slope
from app.config import SAMPLE_DATA_DIR
from app.graph.seed import app_state
from app.routers.auth import is_non_demo_session, resolve_request_profile
from app.schemas import VisionEventRequest, WelfareResponseRequest, WordTimestamp
from app.session_store import get_isolated_state, save_isolated_state

router = APIRouter(prefix="/api", tags=["agents"])


class RedactTextRequest(BaseModel):
    text: str
    include_sample_image: bool = False


class StorySessionRequest(BaseModel):
    transcript: str
    title: str = "Evening Family Memory"
    language: str = "en-IN"
    month: int = 6
    words: Optional[list[WordTimestamp]] = None


class CallInitRequest(BaseModel):
    language: str = "en-IN"
    warnings: list[str] = []


class CheckinRequest(BaseModel):
    actor: str = "Lakshmi (Home Attendant)"
    message: str
    delay_minutes: int = 0


class MealPlanRequest(BaseModel):
    ingredients: list[str] = []


class SchemeRefreshRequest(BaseModel):
    url: str = "https://www.india.gov.in/spotlight/ayushman-bharat-pradhan-mantri-jan-arogya-yojana"


# ---------------------------------------------------------------------------
# Agent 1: MaskVault
# ---------------------------------------------------------------------------
@router.post("/maskvault/redact")
async def maskvault_redact_text(body: RedactTextRequest):
    img_bytes = None
    if body.include_sample_image:
        sample_rx = SAMPLE_DATA_DIR / "prescription_strip.png"
        if sample_rx.exists():
            img_bytes = sample_rx.read_bytes()
    res = await maskvault_agent.redact(body.text, image_bytes=img_bytes)
    return res.model_dump()


@router.post("/maskvault/redact-file")
async def maskvault_redact_file(file: UploadFile = File(...)):
    raw = await file.read()
    fname = (file.filename or "").lower()
    if fname.endswith((".png", ".jpg", ".jpeg", ".webp")):
        # Run real OCR/Rekognition text extraction on the uploaded image itself
        # (never inject synthetic patient PII onto clean pill-strip photos!)
        from PIL import Image
        import io as _io

        extracted_txt = ""
        try:
            img = Image.open(_io.BytesIO(raw)).convert("RGB")
            boxes, _ = maskvault_agent._extract_word_boxes(raw, img, known_text="")
            extracted_txt = " ".join(str(b.get("text", "")) for b in boxes).strip()
        except Exception:
            extracted_txt = ""
        res = await maskvault_agent.redact(extracted_txt, image_bytes=raw)
    else:
        text = raw.decode("utf-8", errors="ignore")
        res = await maskvault_agent.redact(text)
    return res.model_dump()


# ---------------------------------------------------------------------------
# Agent 2: KathaPulse
# ---------------------------------------------------------------------------
@router.get("/kathapulse/history")
async def kathapulse_history(request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        return {
            "baseline": {},
            "slope_per_month": 0.0,
            "assessments": iso.get("assessments", []),
            "forecast": {"points": [], "model": "awaiting_baseline"},
            "disclaimer": "Non-Diagnostic Longitudinal Screening Support — Share with Qualified Physician.",
        }

    from app.cognitive.forecast import forecast_cognitive_trajectory

    return {
        "baseline": app_state.baseline,
        "slope_per_month": compute_slow_drift_slope(app_state.assessments),
        "assessments": [a.model_dump() for a in app_state.assessments],
        "forecast": forecast_cognitive_trajectory(app_state.assessments, horizon_months=6),
        "disclaimer": "Non-Diagnostic Longitudinal Screening Support — Share with Qualified Physician.",
    }


@router.get("/kathapulse/storybooks")
async def kathapulse_storybooks(request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        return {"storybooks": iso.get("stories", [])}
    return {"storybooks": [b.model_dump() for b in app_state.storybooks]}


@router.post("/kathapulse/call")
async def kathapulse_call(body: CallInitRequest):
    return await kathapulse_agent.initiate_voice_checkin(
        language=body.language, warnings=body.warnings
    )


@router.post("/kathapulse/session")
async def kathapulse_session(body: StorySessionRequest):
    return await kathapulse_agent.process_story_session(
        transcript=body.transcript,
        title=body.title,
        language=body.language,
        month=body.month,
        words=body.words,
    )


@router.post("/kathapulse/story-audio")
async def kathapulse_story_audio(
    request: Request,
    audio: UploadFile = File(...),
    title: str = Form(default=""),
    transcript: str = Form(default=""),
    language: str = Form(default="en-IN"),
    duration_sec: Optional[float] = Form(default=None),
    word_timestamps_json: Optional[str] = Form(default=None),
):
    import json

    raw_bytes = await audio.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty audio upload")

    parsed_words: Optional[list[WordTimestamp]] = None
    if word_timestamps_json:
        try:
            items = json.loads(word_timestamps_json)
            if isinstance(items, list) and items:
                parsed_words = [WordTimestamp(**w) for w in items]
        except Exception:
            parsed_words = None

    res = await kathapulse_agent.save_story_audio(
        audio_bytes=raw_bytes,
        filename=audio.filename or "story.webm",
        content_type=audio.content_type or "audio/webm",
        transcript=transcript,
        title=title,
        language=language,
        duration_sec=duration_sec,
        words=parsed_words,
    )
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        if res.get("storybook"):
            iso.setdefault("stories", []).insert(0, res["storybook"])
        if res.get("assessment"):
            iso.setdefault("assessments", []).append(res["assessment"])
        save_isolated_state(prof["user_id"], iso)
    return res


@router.get("/kathapulse/audio/{story_id}")
async def kathapulse_stream_audio(story_id: str):
    import re
    from app.config import STATE_DIR

    if not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", story_id):
        raise HTTPException(status_code=400, detail="Invalid story_id")

    audio_dir = STATE_DIR / "audio"
    mime_map = {
        ".webm": "audio/webm",
        ".wav": "audio/wav",
        ".mp3": "audio/mpeg",
        ".ogg": "audio/ogg",
        ".m4a": "audio/mp4",
    }
    for ext, mime in mime_map.items():
        candidate = audio_dir / f"{story_id}{ext}"
        if candidate.exists():
            return FileResponse(
                candidate,
                media_type=mime,
                headers={"Accept-Ranges": "bytes", "Cache-Control": "no-cache"},
            )
    raise HTTPException(status_code=404, detail="Recorded story audio not found")


@router.post("/kathapulse/stage-cliff")
async def kathapulse_stage_cliff():
    return await kathapulse_agent.run_month6_stage_cliff()


@router.get("/kathapulse/brief.pdf")
async def kathapulse_brief_pdf():
    pdf_bytes = kathapulse_agent.build_brief_pdf()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="KutumbOS_Neurologist_Speech_Drift_Brief.pdf"'
        },
    )


# ---------------------------------------------------------------------------
# Agent 3: DischargeShield
# ---------------------------------------------------------------------------
@router.get("/discharge/latest")
async def discharge_latest(request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        return {"audit": get_isolated_state(prof).get("last_discharge_audit")}
    return {"audit": app_state.last_discharge_audit}


@router.post("/discharge/audit")
async def discharge_audit(
    request: Request,
    pdf: Optional[UploadFile] = File(default=None),
    pill_image: Optional[UploadFile] = File(default=None),
    use_sample: bool = Form(default=False),
):
    if pdf is not None and not use_sample:
        pdf_bytes = await pdf.read()
        filename = pdf.filename or "uploaded_discharge.pdf"
    else:
        sample_pdf = SAMPLE_DATA_DIR / "discharge_summary_savitri.pdf"
        pdf_bytes = sample_pdf.read_bytes()
        filename = sample_pdf.name

    img_bytes = await pill_image.read() if pill_image is not None else None
    res = await discharge_shield_agent.audit_discharge(
        pdf_bytes=pdf_bytes, filename=filename, image_bytes=img_bytes
    )
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        iso["last_discharge_audit"] = res.model_dump()
        save_isolated_state(prof["user_id"], iso)
    return res.model_dump()


# ---------------------------------------------------------------------------
# Agent 4: KavachScam
# ---------------------------------------------------------------------------
@router.get("/kavach/latest")
async def kavach_latest(request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        return {"result": get_isolated_state(prof).get("last_scam_result")}
    return {"result": app_state.last_scam_result}


@router.post("/kavach/analyze")
async def kavach_analyze(
    request: Request,
    audio: Optional[UploadFile] = File(default=None),
    transcript: Optional[str] = Form(default=None),
    use_sample: bool = Form(default=True),
    language: str = Form(default="auto"),
):
    audio_bytes = await audio.read() if audio is not None else None
    res = await kavach_scam_agent.analyze_call(
        audio_bytes=audio_bytes,
        transcript=transcript,
        use_sample=use_sample if audio_bytes is None else False,
        language=language,
    )
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        iso["last_scam_result"] = res.model_dump()
        save_isolated_state(prof["user_id"], iso)
    return res.model_dump()


# ---------------------------------------------------------------------------
# Agent 5: VisionGuard & KidsFit
# ---------------------------------------------------------------------------
@router.get("/vision/status")
async def vision_status():
    return app_state.last_vision_state


@router.post("/vision/event")
async def vision_event(body: VisionEventRequest):
    return await vision_guard_agent.handle_pose_event(body, auto_escalate_after_sec=10)


@router.post("/vision/welfare-response")
async def vision_welfare_response(body: WelfareResponseRequest):
    return await vision_guard_agent.handle_welfare_response(
        responded_ok=body.responded_ok,
        alert_id=body.alert_id,
        transcript=body.transcript,
    )


# ---------------------------------------------------------------------------
# Agent 6: VayuDisaster
# ---------------------------------------------------------------------------
@router.get("/vayu/status")
async def vayu_status(demo_heat_override: bool = False):
    return await vayu_disaster_agent.check_hazards(demo_heat_override=demo_heat_override)


# ---------------------------------------------------------------------------
# Agent 7: SarkariHaq & BillAudit
# ---------------------------------------------------------------------------
@router.get("/sarkari/schemes")
async def sarkari_schemes(
    request: Request,
    q: Optional[str] = None,
    age: Optional[int] = None,
    state: Optional[str] = None,
    role: Optional[str] = None,
):
    prof = resolve_request_profile(request)
    non_demo = is_non_demo_session(prof)
    members = prof.get("members", []) if (non_demo and prof is not None) else None
    schemes = await sarkari_haq_agent.match_schemes(
        query=q,
        members=members,
        is_demo=not non_demo,
        test_age=age,
        test_state=state,
        test_role=role,
    )
    return {"schemes": schemes}


@router.post("/schemes/refresh-live")
async def schemes_refresh_live(body: Optional[SchemeRefreshRequest] = None):
    url = (
        body.url
        if body is not None
        else "https://www.india.gov.in/spotlight/ayushman-bharat-pradhan-mantri-jan-arogya-yojana"
    )
    return await sarkari_haq_agent.refresh_live_scheme_portal(url=url)


@router.get("/eval/rag")
async def eval_rag_summary():
    from eval_rag import run_ragas_evaluation

    return await run_ragas_evaluation(run_live_dominoes=False)


@router.get("/sarkari/bill-latest")
async def sarkari_bill_latest(request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        return {"bill_audit": get_isolated_state(prof).get("last_bill_audit")}
    return {"bill_audit": app_state.last_bill_audit}


@router.post("/sarkari/bill-audit")
async def sarkari_bill_audit(
    request: Request,
    bill: Optional[UploadFile] = File(default=None),
    use_sample: bool = Form(default=False),
):
    if bill is not None and not use_sample:
        pdf_bytes = await bill.read()
        fname = bill.filename or "hospital_bill.pdf"
    else:
        sample = SAMPLE_DATA_DIR / "hospital_bill_sample.pdf"
        pdf_bytes = sample.read_bytes()
        fname = sample.name
    res = await sarkari_haq_agent.audit_hospital_bill(pdf_bytes=pdf_bytes, filename=fname)
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        iso["last_bill_audit"] = res
        save_isolated_state(prof["user_id"], iso)
    return res


# ---------------------------------------------------------------------------
# Agent 8: CareOps & Kitchen
# ---------------------------------------------------------------------------
@router.get("/careops/feed")
async def careops_feed(request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        return {
            "is_demo": False,
            "feed": iso.get("caregiver_feed", []),
            "kitchen_plan": iso.get("last_kitchen_plan"),
            "caregivers": prof.get("caregivers", []),
            "members": prof.get("members", []),
        }
    return {
        "is_demo": True,
        "feed": app_state.caregiver_feed,
        "kitchen_plan": app_state.last_kitchen_plan,
        "caregivers": (prof or {}).get("caregivers", []),
        "members": (prof or {}).get("members", []),
    }


@router.post("/careops/checkin")
async def careops_checkin(body: CheckinRequest, request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        backups = [c["name"] for c in prof.get("caregivers", []) if c.get("role") == "Backup Neighbor"]
        entry = await careops_agent.log_caregiver_checkin(
            actor=body.actor,
            message=body.message,
            delay_minutes=body.delay_minutes,
            is_demo=False,
            isolated_state=iso,
            user_id=prof["user_id"],
            backup_contact_name=backups[0] if backups else None,
        )
        return {"entry": entry, "feed": iso.get("caregiver_feed", [])}

    entry = await careops_agent.log_caregiver_checkin(
        actor=body.actor, message=body.message, delay_minutes=body.delay_minutes
    )
    return {"entry": entry, "feed": app_state.caregiver_feed}


@router.post("/kitchen/plan")
async def kitchen_plan(body: MealPlanRequest, request: Request):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        return await careops_agent.generate_dual_meal_plan(
            ingredients=body.ingredients,
            family_members=prof.get("members", []),
            is_demo=False,
            isolated_state=iso,
            user_id=prof["user_id"],
        )
    return await careops_agent.generate_dual_meal_plan(
        ingredients=body.ingredients,
        family_members=(prof or {}).get("members"),
        is_demo=True,
    )


@router.post("/kitchen/scan-fridge")
async def kitchen_scan_fridge(request: Request, image: Optional[UploadFile] = File(default=None)):
    raw = await image.read() if image is not None else b"sample-fridge"
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        return await careops_agent.generate_dual_meal_plan(
            fridge_image_bytes=raw,
            family_members=prof.get("members", []),
            is_demo=False,
            isolated_state=iso,
            user_id=prof["user_id"],
        )
    return await careops_agent.generate_dual_meal_plan(
        fridge_image_bytes=raw,
        family_members=(prof or {}).get("members"),
        is_demo=True,
    )
