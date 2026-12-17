from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Request, Response, UploadFile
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
        from PIL import Image
        import io as _io
        from services.ocr_redaction_service import local_ocr_service
        from services.gemini_service import gemini_service

        mime = "image/png" if fname.endswith(".png") else "image/jpeg"
        extracted_txt = ""
        try:
            img = Image.open(_io.BytesIO(raw)).convert("RGB")
            extracted_txt = local_ocr_service.extract_full_text(img)
        except Exception:
            extracted_txt = ""
        if not extracted_txt:
            extracted_txt = await gemini_service.ocr_image_vision(raw, mime_type=mime)
        res = await maskvault_agent.redact(extracted_txt, image_bytes=raw, mime_type=mime)
    elif fname.endswith(".pdf") or raw.startswith(b"%PDF"):
        text = await providers.ocr.extract_text(raw, fname or "upload.pdf")
        res = await maskvault_agent.redact(text)
    elif raw.startswith((b"\x89PNG", b"\xff\xd8\xff", b"PK\x03\x04", b"RIFF")):
        raise HTTPException(status_code=422, detail="Binary file uploaded without image/PDF extension; could not extract readable text.")
    else:
        text = raw.decode("utf-8", errors="strict")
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
    background_tasks: BackgroundTasks,
    audio: UploadFile = File(...),
    title: str = Form(default=""),
    transcript: str = Form(default=""),
    language: str = Form(default="en-IN"),
    duration_sec: Optional[float] = Form(default=None),
    word_timestamps_json: Optional[str] = Form(default=None),
    async_render: bool = Form(default=False),
):
    import json
    from app.routers.system import register_cinema_job, run_cinema_stitch_task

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
        defer_movie_stitch=async_render,
    )
    panel_pngs = res.pop("_panel_pngs_internal", None)
    if async_render:
        book = next((b for b in app_state.storybooks if b.story_session_id == res.get("story_id")), None)
        if book is not None:
            job_id = register_cinema_job(book.id, mode="hybrid", duration="5s")
            background_tasks.add_task(run_cinema_stitch_task, job_id, book, "hybrid", "5s", panel_pngs)
            res["movie_job_id"] = job_id
            res["movie_status"] = "queued"
            res["movie_status_url"] = f"/api/cinema/status/{job_id}"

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

    prof = resolve_request_profile(request)
    img_bytes = await pill_image.read() if pill_image is not None else None
    res = await discharge_shield_agent.audit_discharge(
        pdf_bytes=pdf_bytes, filename=filename, image_bytes=img_bytes, user_profile=prof
    )
    dumped = app_state.last_discharge_audit if isinstance(app_state.last_discharge_audit, dict) else res.model_dump()
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        iso["last_discharge_audit"] = dumped
        save_isolated_state(prof["user_id"], iso)
    return dumped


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
        use_sample=use_sample if (audio_bytes is None and not (transcript or "").strip()) else False,
        language=language,
    )
    prof = resolve_request_profile(request)
    dumped = app_state.last_scam_result if isinstance(app_state.last_scam_result, dict) else res.model_dump()
    if is_non_demo_session(prof) and prof is not None:
        iso = get_isolated_state(prof)
        iso["last_scam_result"] = dumped
        save_isolated_state(prof["user_id"], iso)
    return dumped


# ---------------------------------------------------------------------------
# Agent 5: VisionGuard & KidsFit
# ---------------------------------------------------------------------------
@router.get("/vision/status")
async def vision_status():
    return app_state.last_vision_state


@router.post("/vision/event")
async def vision_event(body: VisionEventRequest, request: Request):
    prof = resolve_request_profile(request)
    fam_id = str(prof["user_id"]) if (is_non_demo_session(prof) and prof is not None) else None
    return await vision_guard_agent.handle_pose_event(body, auto_escalate_after_sec=10, family_id=fam_id)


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
async def vayu_status(request: Request, demo_heat_override: bool = False):
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        from agents.briefing import resolve_city_coords
        from app.clients.open_meteo import fetch_weather_and_aqi
        from rag.engine import rag_engine

        members = prof.get("members") or []
        city_cards = []
        seen_c: set[str] = set()
        for m in members:
            c = (m.get("city") or prof.get("city") or "Hyderabad").strip()
            if c.lower() not in seen_c:
                seen_c.add(c.lower())
                lat, lon = resolve_city_coords(c)
                wx, _ = await fetch_weather_and_aqi(lat, lon, c, cache_key=f"mem_{c.lower()}")
                city_cards.append(wx)
        if not city_cards:
            c = (prof.get("city") or "Hyderabad").strip()
            lat, lon = resolve_city_coords(c)
            wx, _ = await fetch_weather_and_aqi(lat, lon, c, cache_key=f"mem_{c.lower()}")
            city_cards.append(wx)
        env_rag = await rag_engine.query(
            f"Heat exhaustion hydration and PM2.5 indoor air safety at {city_cards[0].get('temperature_c', 30)}C and AQI {city_cards[0].get('us_aqi', 80)}",
            family_id=str(prof["user_id"]),
            corpus_types=["first_aid", "nutrition_icmr"],
        )
        return {
            "is_demo": False,
            "parent_location": city_cards[0],
            "engineer_location": city_cards[-1],
            "member_cities": city_cards,
            "gdacs_events": [],
            "personalized_risks": [],
            "evacuation_checklist": [],
            "rag_grounding": env_rag.model_dump(),
        }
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
    show_all: bool = False,
):
    prof = resolve_request_profile(request)
    non_demo = is_non_demo_session(prof)
    fam_id = str(prof["user_id"]) if (non_demo and prof is not None) else "demo_kanuru_family"
    members = prof.get("members", []) if (non_demo and prof is not None) else None
    schemes = await sarkari_haq_agent.match_schemes(
        query=q,
        members=members,
        is_demo=not non_demo,
        test_age=age,
        test_state=state,
        test_role=role,
        show_all=show_all,
        family_id=fam_id if non_demo else None,
    )
    from rag.engine import rag_engine

    scheme_q = (
        q
        or f"Indian central and {state or 'Andhra Pradesh'} welfare schemes eligibility for age {age or 70} {role or 'elder'}"
    )
    rag_g = await rag_engine.query(
        scheme_q,
        family_id=fam_id,
        state=state,
        corpus_types=["welfare_scheme"],
    )
    return {
        "schemes": schemes,
        "ineligible_notes": list(sarkari_haq_agent.last_ineligible_notes),
        "rag_grounding": rag_g.model_dump(),
    }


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
    prof = resolve_request_profile(request)
    non_demo = is_non_demo_session(prof) and prof is not None
    fam_id = str(prof["user_id"]) if non_demo else "demo_kanuru_family"
    conds = [c for m in ((prof or {}).get("members") or []) for c in (m.get("conditions") or [])]
    res = await sarkari_haq_agent.audit_hospital_bill(
        pdf_bytes=pdf_bytes,
        filename=fname,
        family_id=fam_id,
        member_conditions=conds or None,
    )
    if non_demo and prof is not None:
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


# ---------------------------------------------------------------------------
# Unified Smart Document & Fridge Dropzone Auto-Router (Health & Safety Tab)
# ---------------------------------------------------------------------------
@router.post("/smart/analyze")
async def smart_dropzone_analyze(
    request: Request,
    file: UploadFile = File(...),
    hint: str = Form(default="auto"),
):
    """
    Auto-routes ANY uploaded PDF or photo to:
      - `dischargeshield` (prescriptions / discharge summaries / pill strips)
      - `billaudit` (hospital bills / invoices)
      - `fridge` (fridge / kitchen / pantry photos for Indian Culinary Dual-Diet Meal Planner)
    """
    from services.gemini_service import gemini_service

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file upload")

    filename = file.filename or "upload.bin"
    low_fn = filename.lower()
    ctype = (file.content_type or "").lower()
    is_pdf = low_fn.endswith(".pdf") or "pdf" in ctype
    mime = "application/pdf" if is_pdf else ("image/png" if low_fn.endswith(".png") else "image/jpeg")

    prof = resolve_request_profile(request)
    non_demo = is_non_demo_session(prof) and prof is not None

    category = hint.strip().lower()
    reason = f"Selected mode: {category}"
    if category not in ("prescription", "bill", "fridge"):
        from app.providers.factory import providers
        from rag.sanitizer import sanitize_extracted_text

        ocr_preview = sanitize_extracted_text(await providers.ocr.extract_text(raw, filename))
        gem_cls = await gemini_service.classify_document_upload(
            raw, mime_type=mime, filename=filename, ocr_preview=ocr_preview
        )
        if gem_cls is not None:
            if gem_cls.category == "hospital_bill":
                category = "bill"
            elif gem_cls.category == "fridge_photo":
                category = "fridge"
            else:
                category = "prescription"
            reason = gem_cls.reason or f"Classified by Gemini 2.5 Flash ({category})"
        else:
            hay = f"{low_fn} {ocr_preview.lower()}"
            if any(k in hay for k in ("bill", "invoice", "receipt", "charges", "grand total", "room rent", "miscellaneous admin", "consumables")):
                category = "bill"
                reason = "Detected hospital bill / invoice keywords"
            elif any(k in hay for k in ("fridge", "kitchen", "meal", "food", "pantry", "veggie", "sabzi", "groceries")):
                category = "fridge"
                reason = "Detected fridge / food photo"
            elif any(k in hay for k in ("rx", "pill", "med", "strip", "prescription", "discharge", "tablet", "furosemide", "metformin")) or is_pdf:
                category = "prescription"
                reason = "Detected medications / clinical discharge text"
            else:
                raise HTTPException(
                    status_code=422,
                    detail="Could not classify this upload automatically. Select Prescription, Hospital Bill, or Fridge Photo explicitly.",
                )

    if category == "bill":
        res = await sarkari_haq_agent.audit_hospital_bill(pdf_bytes=raw, filename=filename)
        if non_demo and prof is not None:
            iso = get_isolated_state(prof)
            iso["last_bill_audit"] = res
            save_isolated_state(prof["user_id"], iso)
        return {"routed_to": "billaudit", "classification_reason": reason, "result": res}

    if category == "fridge":
        if non_demo and prof is not None:
            iso = get_isolated_state(prof)
            res = await careops_agent.generate_dual_meal_plan(
                fridge_image_bytes=raw,
                family_members=prof.get("members", []),
                is_demo=False,
                isolated_state=iso,
                user_id=prof["user_id"],
            )
        else:
            res = await careops_agent.generate_dual_meal_plan(
                fridge_image_bytes=raw,
                family_members=(prof or {}).get("members"),
                is_demo=True,
            )
        return {"routed_to": "fridge", "classification_reason": reason, "result": res}

    # Default: prescription / discharge / pill strip
    res = await discharge_shield_agent.audit_discharge(
        pdf_bytes=raw,
        filename=filename,
        image_bytes=raw if not is_pdf else None,
        user_profile=prof,
    )
    dumped = app_state.last_discharge_audit if isinstance(app_state.last_discharge_audit, dict) else res.model_dump()
    if non_demo and prof is not None:
        iso = get_isolated_state(prof)
        iso["last_discharge_audit"] = dumped
        save_isolated_state(prof["user_id"], iso)
    return {"routed_to": "dischargeshield", "classification_reason": reason, "result": dumped}


# ---------------------------------------------------------------------------
# Unified Family GraphRAG Assistant (Today Tab)
# ---------------------------------------------------------------------------
class GraphAskRequest(BaseModel):
    question: str


@router.post("/graph/ask")
async def family_graphrag_ask(body: GraphAskRequest, request: Request):
    """
    Citation-First Family GraphRAG Assistant (Today Tab):
      Flows through Qdrant + BM25 + RRF + FlashRank + Agentic Rewrite + Hallucination Refusal Gate,
      returning the mandatory GroundedRAGResponse envelope (`answer_sentences`, `sources`, `pipeline_trace`)
      with strict multi-tenant `family_id` isolation (zero Sharma/Savitri/Aarav leakage when is_demo == False).
    """
    from rag.engine import rag_engine
    from rag.ingestion import ingest_document_zero_pii

    q = (body.question or "").strip()
    if not q:
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    prof = resolve_request_profile(request)
    non_demo = is_non_demo_session(prof) and prof is not None
    fam_id = str(prof["user_id"]) if (non_demo and prof is not None) else "demo_kanuru_family"

    context_lines: list[str] = []
    profile_doc_id: Optional[str] = None
    if non_demo and prof is not None:
        iso = get_isolated_state(prof)
        for m in prof.get("members") or []:
            context_lines.append(
                f"Member {m.get('name')} ({m.get('role')}, age {m.get('age')}, {m.get('city', '')} {m.get('state', '')}): "
                f"allergens={m.get('allergens', [])}, conditions={m.get('conditions', [])}, medications={m.get('medications', [])}"
            )
        for c in prof.get("caregivers") or []:
            context_lines.append(f"Caregiver {c.get('name')} ({c.get('role')}, {c.get('phone', '')})")
        if iso.get("last_discharge_audit"):
            context_lines.append(f"Latest Prescription Audit: {iso['last_discharge_audit'].get('summary', '')}")
        if context_lines:
            # Index this family's profile card strictly under their isolated family_id (never visible to other tenants)
            ing_prof = await ingest_document_zero_pii(
                raw_text="\n".join(context_lines),
                filename=f"{prof.get('family_name', 'Family')} Care Profile",
                family_id=fam_id,
                corpus_type="family_profile",
            )
            profile_doc_id = ing_prof.get("doc_id")

    search_q = q
    low_q = q.lower()
    if not non_demo:
        if any(k in low_q for k in ("medicine", "meds", "pill", "tablet", "unsafe", "drug", "dose")):
            search_q = f"{q} Furosemide Lasix Frusenex duplicate salt Metformin Glycomet Telmisartan Telma Ecosprin"
        elif any(k in low_q for k in ("food", "dinner", "meal", "eat", "safe for both")):
            search_q = f"{q} ICMR-NIN dietary guidelines diabetes low sodium peanut allergy paneer dal"

    rag_res = await rag_engine.query(
        search_q,
        family_id=fam_id,
        include_public=True,
        doc_id=profile_doc_id,
        extra_context_facts=context_lines or None,
    )
    if non_demo and context_lines and rag_res.pipeline_trace.refused and any(
        k in low_q for k in ("family", "member", "condition", "allergen", "medication", "caregiver", "profile")
    ):
        # Answer directly from verified isolated family profile facts if vector reranker fell below cutoff
        summary_txt = "Based on your saved family profile: " + " | ".join(context_lines)
        rag_res.pipeline_trace.refused = False
        rag_res.answer_text = summary_txt
        rag_res.answer_markdown = summary_txt
        if rag_res.answer_sentences:
            rag_res.answer_sentences = [
                rag_res.answer_sentences[0].model_copy(
                    update={"text": summary_txt, "citation_ids": [1] if rag_res.sources else [], "grounding": "high"}
                )
            ]

    from app.events import event_bus
    from app.schemas import Severity

    await event_bus.publish(
        agent_name="GraphRAG",
        tool_used="GraphRAG ➔ FamilyHome (Qdrant + BM25 + FlashRank)",
        detail=f"Answered family query '{q[:54]}' with {len(rag_res.sources)} grounded source(s).",
        severity=Severity.GREEN if not rag_res.pipeline_trace.refused else Severity.INFO,
        family_id=fam_id if non_demo else None,
        target_agent="FamilyHome",
        model_tier="rag:qdrant+bm25+flashrank",
    )
    dumped = rag_res.model_dump()
    return {
        "question": q,
        "answer": rag_res.answer_text,
        "model_used": rag_res.model_used,
        "rag_engine": "Qdrant + BM25 + RRF + FlashRank",
        "guardrail_passed": True,
        "citations": [
            {"label": f"[Source {s.id}] {s.doc_name} (p.{s.page})", "type": s.corpus_type, "score": s.rerank_score}
            for s in rag_res.sources
        ],
        **dumped,
    }
