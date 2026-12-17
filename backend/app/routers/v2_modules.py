from __future__ import annotations

from typing import Any, Literal, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel

from agents.briefing import briefing_agent
from agents.doses_scribe import doses_scribe_agent
from agents.emergency_ice import emergency_ice_agent
from agents.kutumbvault import kutumbvault_agent
from agents.labpulse import labpulse_agent
from agents.smritiguard import smritiguard_agent
from agents.studybuddy import studybuddy_agent
from app.agents.careops import careops_agent
from app.agents.dischargeshield import discharge_shield_agent
from app.agents.sarkarihaq import sarkari_haq_agent
from app.graph.seed import app_state
from app.routers.auth import DEMO_FAMILY_PROFILE, is_non_demo_session, resolve_request_profile
from app.routers.rag import build_cited_dispute_letter
from app.session_store import get_isolated_state, save_isolated_state
from db.sqlite_store import sqlite_store
from services.gemini_service import gemini_service

router = APIRouter(prefix="/api", tags=["kutumbos-v2-modules"])


def _tenant_ctx(request: Request) -> tuple[str, dict[str, Any], bool]:
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        return str(prof["user_id"]), prof, False
    demo_p = prof if (prof and prof.get("is_demo")) else DEMO_FAMILY_PROFILE
    return "demo_kanuru_family", demo_p, True


def _resolve_member(prof: dict[str, Any], member_id: str, is_demo: bool) -> dict[str, Any]:
    import re as _re

    def _slug(val: str) -> str:
        return _re.sub(r"[^a-z0-9]+", "_", (val or "").lower()).strip("_")

    members = prof.get("members") or []
    target_slug = _slug(member_id)
    for m in members:
        mid = str(m.get("id") or "")
        mname_slug = _slug(str(m.get("name") or ""))
        if mid == member_id or (target_slug and (target_slug == _slug(mid) or target_slug == mname_slug or mname_slug.startswith(target_slug))):
            return m
    if members:
        return members[0]
    if is_demo:
        return DEMO_FAMILY_PROFILE["members"][0]
    return {
        "id": member_id or "member_1",
        "name": prof.get("parent_name", "Family Member"),
        "role": "adult",
        "age": 35,
        "gender": "Female",
        "blood_group": "O+",
        "city": prof.get("city", ""),
        "state": prof.get("state", ""),
        "allergens": [],
        "conditions": [],
    }


# ---------------------------------------------------------------------------
# Module 2: Smart Universal Dropzone Classifier (6 Categories)
# ---------------------------------------------------------------------------
@router.post("/smart-scan")
async def smart_universal_scan(
    request: Request,
    file: UploadFile = File(...),
    hint: str = Form(default="auto"),
    member_id: str = Form(default=""),
):
    fam_id, prof, is_demo = _tenant_ctx(request)
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file upload")

    filename = file.filename or "upload.pdf"
    low_fn = filename.lower()
    ctype = (file.content_type or "").lower()
    is_pdf = low_fn.endswith(".pdf") or "pdf" in ctype or raw.startswith(b"%PDF")
    mime = "application/pdf" if is_pdf else ("image/png" if (low_fn.endswith(".png") or raw.startswith(b"\x89PNG")) else "image/jpeg")

    valid_cats = ("prescription", "lab_report", "hospital_bill", "fridge_photo", "policy_vault", "textbook")
    cat = hint.strip().lower()
    if cat == "insurance_vault":
        cat = "policy_vault"
    reason = f"Explicit mode: {cat}"

    if cat not in valid_cats:
        from app.providers.factory import providers
        from rag.sanitizer import is_binary_or_garbage, sanitize_extracted_text

        ocr_preview = sanitize_extracted_text(await providers.ocr.extract_text(raw, filename))
        if is_binary_or_garbage(ocr_preview):
            ocr_preview = ""

        gem_cls = await gemini_service.classify_document_upload(
            raw, mime_type=mime, filename=filename, ocr_preview=ocr_preview
        )
        if gem_cls is not None and gem_cls.category in valid_cats:
            cat = gem_cls.category
            reason = gem_cls.reason or f"Classified by Gemini 2.5 Flash ({cat})"
        else:
            hay = f"{low_fn} {ocr_preview.lower()}"
            if any(k in hay for k in ("hba1c", "creatinine", "cholesterol", "egfr", "triglycerides", "pathology", "lab report", "laboratory", "reference range", "fasting glucose")):
                cat, reason = "lab_report", "Detected clinical lab biomarkers in upload"
            elif any(k in hay for k in ("hospital bill", "invoice", "bill no", "grand total", "room rent", "miscellaneous admin", "admission fee", "consumables", "receipt")):
                cat, reason = "hospital_bill", "Detected itemized hospital billing charges"
            elif any(k in hay for k in ("policy", "sum insured", "nominee", "insurance", "vault", "irdai", "vehicle rc", "deed", "epfo")):
                cat, reason = "policy_vault", "Detected insurance/legal policy terms"
            elif any(k in hay for k in ("ncert", "chapter", "textbook", "evaporation", "photosynthesis", "syllabus", "lesson")):
                cat, reason = "textbook", "Detected school textbook / NCERT content"
            elif any(k in hay for k in ("fridge", "kitchen", "grocery", "groceries", "vegetable", "paneer", "mango pickle", "peanut butter")):
                cat, reason = "fridge_photo", "Detected fridge / food keywords"
            elif any(k in hay for k in ("rx", "prescription", "discharge", "tablet", "tab.", "capsule", "cap.", "furosemide", "metformin", "telmisartan", "dosage", "mg ")):
                cat, reason = "prescription", "Detected prescription / discharge medication terms"
            else:
                raise HTTPException(
                    status_code=422,
                    detail="Could not auto-classify this upload reliably (Vision classifier unavailable or image has no readable text). Please select a specific tab (Prescription, Lab Report, Hospital Bill, Fridge Photo, Policy / Vault, or Textbook).",
                )

    target_mem = member_id.strip() or str((prof.get("members") or [{}])[0].get("id") or ("grandparent_savitri" if is_demo else "member_1"))
    target_mem_name = str(
        next((m.get("name") for m in (prof.get("members") or []) if str(m.get("id")) == target_mem), "")
    )

    if cat == "lab_report":
        res = await labpulse_agent.upload_lab_report(
            file_bytes=raw,
            filename=filename,
            family_id=fam_id,
            member_id=target_mem,
            member_name=target_mem_name,
        )
        return {"routed_to": "lab_report", "classification_reason": reason, "result": res}

    if cat == "hospital_bill":
        conds = [c for m in (prof.get("members") or []) for c in (m.get("conditions") or [])]
        res = await sarkari_haq_agent.audit_hospital_bill(
            pdf_bytes=raw,
            filename=filename,
            family_id=fam_id,
            member_conditions=conds or None,
        )
        if not is_demo:
            iso = get_isolated_state(prof)
            iso["last_bill_audit"] = res
            save_isolated_state(fam_id, iso)
        return {"routed_to": "hospital_bill", "classification_reason": reason, "result": res}

    if cat == "policy_vault":
        res = await kutumbvault_agent.upload_vault_document(
            file_bytes=raw, filename=filename, family_id=fam_id
        )
        return {"routed_to": "policy_vault", "classification_reason": reason, "result": res}

    if cat == "textbook":
        res = await studybuddy_agent.upload_textbook(
            file_bytes=raw, filename=filename, family_id=fam_id, member_id=target_mem
        )
        return {"routed_to": "textbook", "classification_reason": reason, "result": res}

    if cat == "fridge_photo":
        iso = get_isolated_state(prof) if not is_demo else None
        res = await careops_agent.generate_dual_meal_plan(
            fridge_image_bytes=raw,
            family_members=prof.get("members", []),
            is_demo=is_demo,
            isolated_state=iso,
            user_id=fam_id if not is_demo else None,
        )
        return {"routed_to": "fridge_photo", "classification_reason": reason, "result": res}

    res = await discharge_shield_agent.audit_discharge(
        pdf_bytes=raw,
        filename=filename,
        image_bytes=raw if not is_pdf else None,
        user_profile=prof,
    )
    dumped = app_state.last_discharge_audit if isinstance(app_state.last_discharge_audit, dict) else res.model_dump()
    if not is_demo:
        iso = get_isolated_state(prof)
        iso["last_discharge_audit"] = dumped
        save_isolated_state(fam_id, iso)
    return {"routed_to": "prescription", "classification_reason": reason, "result": dumped}


# Spec route alias for Module 3 (DischargeShield 2.0)
@router.post("/discharge/analyze")
async def discharge_analyze_alias(
    request: Request,
    pdf: Optional[UploadFile] = File(default=None),
    pill_image: Optional[UploadFile] = File(default=None),
    use_sample: bool = Form(default=False),
):
    from app.routers.agents import discharge_audit

    return await discharge_audit(request=request, pdf=pdf, pill_image=pill_image, use_sample=use_sample)


# Spec route aliases for Module 6 (BillAudit 2.0)
@router.post("/bill/audit")
async def bill_audit_alias(
    request: Request,
    bill: Optional[UploadFile] = File(default=None),
    use_sample: bool = Form(default=False),
):
    from app.routers.agents import sarkari_bill_audit

    return await sarkari_bill_audit(request=request, bill=bill, use_sample=use_sample)


class DisputeLetterRequest(BaseModel):
    bill_audit: Optional[dict[str, Any]] = None


@router.post("/bill/dispute-letter")
async def bill_dispute_letter_post(request: Request, body: Optional[DisputeLetterRequest] = None):
    fam_id, prof, is_demo = _tenant_ctx(request)
    bill = (body.bill_audit if body else None) or (
        get_isolated_state(prof).get("last_bill_audit") if not is_demo else app_state.last_bill_audit
    )
    if not bill:
        raise HTTPException(status_code=404, detail="No audited hospital bill available yet.")
    letter = build_cited_dispute_letter(bill, family_name=prof.get("family_name", "Family"))
    return {"dispute_letter": letter}


# ---------------------------------------------------------------------------
# Module 4: LabPulse RAG
# ---------------------------------------------------------------------------
@router.post("/labs/upload")
async def labs_upload(
    request: Request,
    file: UploadFile = File(...),
    member_id: str = Form(default=""),
):
    fam_id, prof, is_demo = _tenant_ctx(request)
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty lab report upload")
    target_mem = member_id.strip() or str((prof.get("members") or [{}])[0].get("id") or ("grandparent_savitri" if is_demo else "member_1"))
    target_name = str(next((m.get("name") for m in (prof.get("members") or []) if str(m.get("id")) == target_mem), ""))
    return await labpulse_agent.upload_lab_report(
        file_bytes=raw,
        filename=file.filename or "lab_report.pdf",
        family_id=fam_id,
        member_id=target_mem,
        member_name=target_name,
    )


@router.get("/labs/trends/{member_id}")
async def labs_trends(member_id: str, request: Request):
    fam_id, _, _ = _tenant_ctx(request)
    return await labpulse_agent.get_trends(family_id=fam_id, member_id=member_id)


@router.get("/labs/doctor-brief/{member_id}")
async def labs_doctor_brief(member_id: str, request: Request):
    fam_id, prof, is_demo = _tenant_ctx(request)
    mem = _resolve_member(prof, member_id, is_demo)
    pdf_bytes = await labpulse_agent.build_doctor_brief_pdf(
        family_id=fam_id,
        member_id=str(mem.get("id", member_id)),
        member_name=str(mem.get("name", "Family Member")),
        member_age=int(mem.get("age", 0) or 0),
        conditions=list(mem.get("conditions") or []),
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="kutumbos_pre_doctor_brief_{member_id}.pdf"'},
    )


# ---------------------------------------------------------------------------
# Module 5: Dose Adherence, Refill Tracker & Doctor-Visit Audio Scribe
# ---------------------------------------------------------------------------
class DoseLogRequest(BaseModel):
    medication_id: str
    member_id: str = ""
    med_name: str
    slot: Literal["Morning", "Afternoon", "Night"] = "Morning"
    status: Literal["taken", "skipped"] = "taken"


class AddMedicationRequest(BaseModel):
    member_id: str = ""
    brand_name: str
    generic_salt: str
    dosage: str = ""
    schedule_code: str = "1-0-0"
    days_remaining: int = 15


class RefillRequest(BaseModel):
    medication_id: str
    add_days: int = 30


@router.get("/doses/today")
async def doses_today(request: Request, member_id: Optional[str] = None):
    fam_id, _, _ = _tenant_ctx(request)
    return doses_scribe_agent.get_today_doses(family_id=fam_id, member_id=member_id)


@router.post("/doses/log")
async def doses_log(body: DoseLogRequest, request: Request):
    from app.events import event_bus
    from app.schemas import Severity

    fam_id, prof, is_demo = _tenant_ctx(request)
    mem_id = body.member_id or str((prof.get("members") or [{}])[0].get("id") or ("grandparent_savitri" if is_demo else "member_1"))
    entry = sqlite_store.log_dose(
        family_id=fam_id,
        member_id=mem_id,
        medication_id=body.medication_id,
        med_name=body.med_name,
        slot=body.slot,
        status=body.status,
    )
    today = doses_scribe_agent.get_today_doses(family_id=fam_id)
    if not entry.get("already_logged"):
        await event_bus.publish(
            agent_name="DoseGuard",
            tool_used="DoseGuard ➔ ElderVoice & Briefing",
            detail=f"Logged {body.med_name} ({body.slot}) as {body.status.upper()} — adherence {today['adherence_pct']}%.",
            severity=Severity.GREEN if body.status == "taken" else Severity.AMBER,
            family_id=fam_id,
            target_agent="ElderVoice",
            model_tier="sqlite:dose-guard",
        )
    return {"logged": entry, "today": today}


@router.post("/doses/add")
async def doses_add(body: AddMedicationRequest, request: Request):
    from app.events import event_bus
    from app.schemas import Severity

    fam_id, prof, is_demo = _tenant_ctx(request)
    mem_id = body.member_id or str((prof.get("members") or [{}])[0].get("id") or ("grandparent_savitri" if is_demo else "member_1"))
    med = sqlite_store.upsert_medication(
        family_id=fam_id,
        member_id=mem_id,
        brand_name=body.brand_name,
        generic_salt=body.generic_salt,
        dosage=body.dosage,
        schedule_code=body.schedule_code,
        days_remaining=body.days_remaining,
        source="manual",
    )
    await event_bus.publish(
        agent_name="DoseGuard",
        tool_used="DoseGuard ➔ ElderVoice & EmergencyICE",
        detail=f"Added {body.brand_name} ({body.generic_salt}, {body.schedule_code}) to active family regimen.",
        severity=Severity.GREEN,
        family_id=fam_id,
        target_agent="EmergencyICE",
        model_tier="sqlite:dose-guard",
    )
    return {"medication": med, "today": doses_scribe_agent.get_today_doses(family_id=fam_id)}


@router.post("/doses/refill")
async def doses_refill(body: RefillRequest, request: Request):
    from app.events import event_bus
    from app.schemas import Severity

    fam_id, _, _ = _tenant_ctx(request)
    meds = sqlite_store.list_medications(fam_id)
    target = next((m for m in meds if m["id"] == body.medication_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Medication not found")
    updated = sqlite_store.upsert_medication(
        family_id=fam_id,
        member_id=target["member_id"],
        brand_name=target["brand_name"],
        generic_salt=target["generic_salt"],
        dosage=target["dosage"],
        schedule_code=target["schedule_code"],
        slots=target["slots"],
        days_remaining=int(target["days_remaining"]) + int(body.add_days),
        source=target["source"],
    )
    await event_bus.publish(
        agent_name="DoseGuard",
        tool_used="DoseGuard ➔ CareOps Refill Sync",
        detail=f"Refilled {target['brand_name']} (+{body.add_days}d -> {updated['days_remaining']}d stock).",
        severity=Severity.GREEN,
        family_id=fam_id,
        target_agent="CareOps",
        model_tier="sqlite:dose-guard",
    )
    return {"medication": updated, "today": doses_scribe_agent.get_today_doses(family_id=fam_id)}


@router.post("/scribe/consultation")
async def scribe_consultation(
    request: Request,
    audio: Optional[UploadFile] = File(default=None),
    transcript: str = Form(default=""),
    language: str = Form(default="auto"),
    member_id: str = Form(default=""),
):
    fam_id, prof, is_demo = _tenant_ctx(request)
    raw = await audio.read() if audio is not None else None
    mem_id = member_id.strip() or str((prof.get("members") or [{}])[0].get("id") or ("grandparent_savitri" if is_demo else "member_1"))
    return await doses_scribe_agent.scribe_consultation(
        family_id=fam_id,
        member_id=mem_id,
        audio_bytes=raw,
        filename=audio.filename if audio and audio.filename else "consultation.webm",
        transcript_override=transcript,
        language=language,
        is_demo=is_demo,
    )


# ---------------------------------------------------------------------------
# Module 7: KutumbVault RAG
# ---------------------------------------------------------------------------
class VaultQueryRequest(BaseModel):
    question: str


@router.post("/vault/upload")
async def vault_upload(
    request: Request,
    file: Optional[UploadFile] = File(default=None),
    raw_text: str = Form(default=""),
    category: str = Form(default="Health Insurance"),
    filename: str = Form(default=""),
):
    fam_id, _, _ = _tenant_ctx(request)
    raw = await file.read() if file is not None else None
    if not raw and not raw_text.strip():
        raise HTTPException(status_code=400, detail="Provide a policy PDF/image or text summary.")
    fname = filename.strip() or (file.filename if file and file.filename else "vault_policy.pdf")
    return await kutumbvault_agent.upload_vault_document(
        file_bytes=raw, raw_text=raw_text.strip(), filename=fname, category=category, family_id=fam_id
    )


@router.post("/vault/query")
async def vault_query(body: VaultQueryRequest, request: Request):
    fam_id, _, _ = _tenant_ctx(request)
    return await kutumbvault_agent.query_vault(family_id=fam_id, question=body.question.strip())


@router.get("/vault/expiries")
async def vault_expiries(request: Request):
    fam_id, _, _ = _tenant_ctx(request)
    return kutumbvault_agent.get_expiries_and_radar(family_id=fam_id)


# ---------------------------------------------------------------------------
# Module 8 POST alias for SarkariHaq 2.0
# ---------------------------------------------------------------------------
class SarkariSearchRequest(BaseModel):
    q: Optional[str] = None
    age: Optional[int] = None
    state: Optional[str] = None
    role: Optional[str] = None


@router.post("/sarkari/schemes")
async def sarkari_schemes_post(body: SarkariSearchRequest, request: Request):
    from app.routers.agents import sarkari_schemes

    return await sarkari_schemes(
        request=request, q=body.q, age=body.age, state=body.state, role=body.role
    )


# ---------------------------------------------------------------------------
# Module 11: Golden Hour Emergency ICE Card & First-Aid RAG
# ---------------------------------------------------------------------------
class EmergencyTriageRequest(BaseModel):
    member_id: str = ""
    incident_type: str = "elder_fall"
    symptoms: str = "Elderly fall detected — possible head impact or hip pain"


@router.get("/emergency/ice/{member_id}")
async def emergency_ice_card(member_id: str, request: Request):
    fam_id, prof, is_demo = _tenant_ctx(request)
    mem = _resolve_member(prof, member_id, is_demo)
    return await emergency_ice_agent.get_ice_card(
        family_id=fam_id,
        member=mem,
        caregivers=prof.get("caregivers") or [],
        parent_name=prof.get("parent_name", "Caregiver"),
        is_demo=is_demo,
    )


@router.post("/emergency/triage")
async def emergency_triage(body: EmergencyTriageRequest, request: Request):
    fam_id, prof, is_demo = _tenant_ctx(request)
    mem_id = body.member_id or str((prof.get("members") or [{}])[0].get("id") or ("grandparent_savitri" if is_demo else "member_1"))
    return await emergency_ice_agent.run_first_aid_triage(
        family_id=fam_id,
        member_id=mem_id,
        incident_type=body.incident_type,
        symptoms=body.symptoms,
    )


# ---------------------------------------------------------------------------
# Module 13: Cross-Lingual Elder Voice RAG Alias (/api/elder/ask)
# ---------------------------------------------------------------------------
class ElderAskRequest(BaseModel):
    question: str
    language: Literal["en-IN", "hi-IN", "te-IN"] = "te-IN"


@router.post("/elder/ask")
async def elder_ask_crosslingual(body: ElderAskRequest, request: Request):
    from app.routers.voice import _maybe_polly_tts
    from rag.engine import rag_engine

    fam_id, _, _ = _tenant_ctx(request)
    rag_res = await rag_engine.query(
        body.question.strip(),
        family_id=fam_id,
        answer_language=body.language,
    )
    audio_url = await _maybe_polly_tts(rag_res.answer_text, body.language)
    return {
        "question": body.question,
        "language": body.language,
        "rewritten_english_query": rag_res.rewritten_english_query,
        "spoken_response": rag_res.answer_text,
        "audio_url": audio_url,
        "rag_grounding": rag_res.model_dump(),
    }


# ---------------------------------------------------------------------------
# Module 14b: Aarav StudyBuddy RAG
# ---------------------------------------------------------------------------
class StudyAskRequest(BaseModel):
    question: str


class StudyQuizRequest(BaseModel):
    topic: str = "Water Cycle, Plants, Food & Nutrition, and Solar System"


@router.post("/studybuddy/upload")
async def studybuddy_upload(
    request: Request,
    file: UploadFile = File(...),
    member_id: str = Form(default=""),
):
    fam_id, _, _ = _tenant_ctx(request)
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty textbook upload")
    return await studybuddy_agent.upload_textbook(
        file_bytes=raw,
        filename=file.filename or "ncert_chapter.pdf",
        family_id=fam_id,
        member_id=member_id,
    )


@router.post("/studybuddy/ask")
async def studybuddy_ask(body: StudyAskRequest, request: Request):
    fam_id, _, is_demo = _tenant_ctx(request)
    return await studybuddy_agent.ask_homework(
        family_id=fam_id, question=body.question.strip(), is_demo=is_demo
    )


@router.post("/studybuddy/quiz")
async def studybuddy_quiz(body: StudyQuizRequest, request: Request):
    fam_id, _, _ = _tenant_ctx(request)
    return await studybuddy_agent.generate_quiz(family_id=fam_id, topic=body.topic.strip())


# ---------------------------------------------------------------------------
# Module 15: Proactive Morning Family Briefing
# ---------------------------------------------------------------------------
@router.get("/briefing/daily")
async def briefing_daily(
    request: Request,
    lang: str = Query(default="en"),
    audio: bool = Query(default=False),
):
    fam_id, prof, is_demo = _tenant_ctx(request)
    return await briefing_agent.generate_daily_briefing(
        family_id=fam_id,
        family_name=prof.get("family_name", "Your Family"),
        members=prof.get("members") or [],
        is_demo=is_demo,
        lang=lang,
        include_audio=audio,
    )


# ---------------------------------------------------------------------------
# Module 17: SmritiGuard — Dementia & Memory Care RAG
# ---------------------------------------------------------------------------
class SmritiAskRequest(BaseModel):
    question: str
    language: Literal["en-IN", "hi-IN", "te-IN"] = "en-IN"
    member_id: str = ""
    force_sundowning: bool = False


class SmritiProfileRequest(BaseModel):
    member_id: str = ""
    profile_text: str


@router.get("/smritiguard/cards")
async def smritiguard_cards(request: Request):
    fam_id, prof, is_demo = _tenant_ctx(request)
    return {
        "family_id": fam_id,
        "is_demo": is_demo,
        "cards": smritiguard_agent.get_photo_cards(
            family_id=fam_id,
            is_demo=is_demo,
            members=prof.get("members") or [],
            caregivers=prof.get("caregivers") or [],
        ),
    }


@router.post("/smritiguard/profile")
async def smritiguard_save_profile(body: SmritiProfileRequest, request: Request):
    fam_id, prof, is_demo = _tenant_ctx(request)
    mem_id = body.member_id or str((prof.get("members") or [{}])[0].get("id") or ("grandparent_savitri" if is_demo else "member_1"))
    return await smritiguard_agent.save_family_memory_profile(
        family_id=fam_id, member_id=mem_id, profile_text=body.profile_text
    )


@router.post("/smritiguard/ask")
async def smritiguard_ask(body: SmritiAskRequest, request: Request):
    fam_id, prof, is_demo = _tenant_ctx(request)
    mem_id = body.member_id or str((prof.get("members") or [{}])[0].get("id") or ("grandparent_savitri" if is_demo else "member_1"))
    return await smritiguard_agent.answer_memory_anchor(
        family_id=fam_id,
        member_id=mem_id,
        question=body.question.strip(),
        language=body.language,
        is_demo=is_demo,
        force_sundowning=body.force_sundowning,
    )


@router.get("/smritiguard/alerts")
async def smritiguard_alerts(request: Request, member_id: Optional[str] = None):
    fam_id, _, _ = _tenant_ctx(request)
    return await smritiguard_agent.get_caregiver_alerts(family_id=fam_id, member_id=member_id)
