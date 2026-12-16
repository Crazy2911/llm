from __future__ import annotations

import re
import time
from typing import Any, Literal, Optional

from fastapi import APIRouter, File, Form, Request, UploadFile
from pydantic import BaseModel

from agents.briefing import resolve_city_coords
from agents.smritiguard import smritiguard_agent
from app.agents.vayudisaster import vayu_disaster_agent
from app.clients.cloudflare_ai import transcribe_audio_whisper
from app.clients.open_meteo import fetch_weather_and_aqi
from app.events import event_bus
from app.graph.seed import app_state
from app.orchestrator.triage import register_alert
from app.persona_utils import format_meds_for_tts, resolve_persona_names
from app.routers.auth import DEMO_FAMILY_PROFILE, is_non_demo_session, resolve_request_profile
from app.schemas import Severity, TriageLevel
from app.session_store import get_isolated_state, save_isolated_state
from db.sqlite_store import sqlite_store

router = APIRouter(prefix="/api/voice", tags=["voice-router"])


class VoiceIntentRequest(BaseModel):
    persona: Literal["amma", "aarav"]
    transcript: str
    language: Literal["en-IN", "hi-IN", "te-IN"] = "en-IN"
    last_spoken: Optional[str] = None


def _tenant_voice_ctx(request: Optional[Request]) -> tuple[str, dict[str, Any], bool]:
    prof = resolve_request_profile(request) if request is not None else None
    if is_non_demo_session(prof) and prof is not None:
        return str(prof["user_id"]), prof, False
    demo_p = prof if (prof and prof.get("is_demo")) else DEMO_FAMILY_PROFILE
    return "demo_kanuru_family", demo_p, True


AMMA_PATTERNS: list[tuple[str, list[str]]] = [
    (
        "SCAM_LOCK",
        [
            r"\bscam\b", r"\bpolice\b", r"\bcbi\b", r"\bupi\b", r"\botp\b", r"\bfraud\b",
            r"\bdigital\s+arrest\b", r"\barrest", r"\bcustoms\b", r"\bransom\b", r"\btransfer\s+money\b",
            r"पुलिस", r"ठगी", r"फ्रॉड", r"गिरफ्तार",
            r"పోలీసు", r"మోసం", r"అరెస్ట్",
        ],
    ),
    (
        "CALL_HELP",
        [
            r"\bhelp\b", r"\bemergency\b", r"\bfell\b", r"\bfall\b", r"\bcall\s+my\s+son\b", r"\bcall\s+rahul\b",
            r"\bdoctor\b", r"\bsos\b", r"\bpain\b", r"\bdizzy\b", r"\bcall\s+for\s+help\b",
            r"bachao", r"madad", r"बचाओ", r"मदद",
            r"సహాయం", r"పడిపోయాను", r"sahayam",
        ],
    ),
    (
        "READ_MEDICINES",
        [
            r"\bmedicine", r"\bpill", r"\btablet", r"\bdose\b", r"\btablets\b", r"\bmeds\b",
            r"dawai", r"goli", r"दवाई", r"दवा", r"गोली",
            r"మందు", r"మాత్ర", r"mandulu",
        ],
    ),
    (
        "CHECK_WEATHER",
        [
            r"\bweather\b", r"\bheat\b", r"\bhot\b", r"\btemp", r"\bair\b", r"\baqi\b", r"\brain\b",
            r"mausam", r"garmi", r"मौसम", r"गर्मी", r"हवा",
            r"వాతావరణం", r"ఎండ", r"వేడి", r"vatavaranam", r"enda",
        ],
    ),
    (
        "MEMORY_ANCHOR",
        [
            r"\bwhere\s+am\s+i\b", r"\bwho\s+is\b", r"\bdaily\s+routine\b", r"\bwhen\s+(?:is|does)\b.*\bcall",
            r"ఎక్కడ\s+ఉన్నాను", r"ఎవరు", r"కहाँ\s+हूँ", r"कौन\s+है",
        ],
    ),
    (
        "REPEAT_LAST",
        [
            r"\brepeat\b", r"\bagain\b", r"\bsay\s+that\s+again\b", r"\bwhat\s+did\s+you\s+say\b",
            r"phir\s+se", r"dobara", r"फिर\s+से", r"दोबारा",
            r"మళ్ళీ", r"మరోసారి", r"malli",
        ],
    ),
    (
        "RECORD_STORY",
        [
            r"\bstory\b", r"\brecord\b", r"\bmemory\b", r"\bkatha\b", r"\bbedtime\b",
            r"kahani", r"कहानी", r"सुना",
            r"కథ", r"చెప్తా",
        ],
    ),
]

_QUESTION_START_RE = re.compile(
    r"^(?:what|when|where|which|who|why|how|can\s+i|is\s+there|does|do\s+i|are\s+my|should\s+i)\b",
    re.I,
)
_FACTUAL_RAG_RE = re.compile(
    r"\b(?:scheme|pension|insurance|policy|nominee|bill|overcharge|lab|hba1c|creatinine|diabetes|hypertension|allergy|diet)\b|\?",
    re.I,
)

AARAV_KIDSFIT_PATTERNS = [
    r"\bexercise\b", r"\bstretch\b", r"\bkidsfit\b", r"\bworkout\b", r"\bjump\b",
    r"\bfitness\b", r"\byoga\b", r"\bposture\b", r"\bdance\b", r"\bmove\b",
    r"कसरत", r"व्यायाम", r"వ్యాయామం",
]

AARAV_LIST_PATTERNS = [
    r"\blist\b", r"\bwhat\s+stories\b", r"\bwhich\s+stories\b", r"\bshow\s+stories\b", r"\ball\s+stories\b",
]


def _classify_amma(text: str) -> str:
    low = text.strip().lower()
    if not low:
        return "CLARIFY_INTENT"
    for action, patterns in AMMA_PATTERNS:
        if any(re.search(p, low) for p in patterns):
            return action
    # Long narrative utterances (e.g. starting a bedtime story without saying "story") should NOT fail inside Document RAG!
    words = low.split()
    if len(words) >= 6 and not _QUESTION_START_RE.match(low) and not _FACTUAL_RAG_RE.search(low):
        return "RECORD_STORY"
    return "CLARIFY_INTENT"


def _match_story_for_child(text: str, books: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    low = text.strip().lower()
    if not books:
        return None
    q_tokens = [
        t
        for t in re.findall(r"[a-z0-9]{3,}", low)
        if t not in {"play", "story", "grandma", "movie", "amma", "the", "for", "please", "want", "hear", "watch"}
    ]
    best_book = None
    best_score = 0
    for b in books:
        title_low = str(b.get("title") or "").lower()
        narr_low = str(b.get("narration_text") or "").lower()
        score = 0
        for tok in q_tokens:
            if tok in title_low:
                score += 5
            elif tok in narr_low:
                score += 2
        if score > best_score:
            best_score = score
            best_book = b
    if best_book is not None and best_score > 0:
        return best_book
    return None


_CITY_TTS_MAP: dict[str, dict[str, str]] = {
    "vijayawada": {"hi-IN": "विजयवाड़ा", "te-IN": "విజయవాడ"},
    "bengaluru": {"hi-IN": "बेंगलुरु", "te-IN": "బెంగళూరు"},
    "bangalore": {"hi-IN": "बेंगलुरु", "te-IN": "బెంగళూరు"},
    "kochi": {"hi-IN": "कोच्चि", "te-IN": "కొచ్చి"},
    "hyderabad": {"hi-IN": "हैदराबाद", "te-IN": "హైదరాబాద్"},
    "chennai": {"hi-IN": "चेन्नई", "te-IN": "చెन्नई"},
    "mumbai": {"hi-IN": "मुंबई", "te-IN": "ముంబై"},
    "delhi": {"hi-IN": "दिल्ली", "te-IN": "ఢిల్లీ"},
    "new delhi": {"hi-IN": "नई दिल्ली", "te-IN": "న్యూఢిల్లీ"},
    "pune": {"hi-IN": "पुणे", "te-IN": "పుణె"},
}


def _localize_city(city: str, lang: str) -> str:
    return _CITY_TTS_MAP.get(city.strip().lower(), {}).get(lang, city)


async def _maybe_polly_tts(text: str, language: str) -> Optional[str]:
    """Indic Voice TTS: Sarvam Bulbul if configured, otherwise Edge-TTS (te-IN-ShrutiNeural, hi-IN-SwaraNeural, en-IN-NeerjaNeural)."""
    import uuid
    from services.sarvam_service import sarvam_service
    from services.supabase_service import supabase_service
    from services.tts_service import edge_tts_service

    if sarvam_service.is_configured:
        wav_bytes = await sarvam_service.synthesize_bulbul(text, language=language)
        if wav_bytes:
            key = f"tts/voice_cmd_{uuid.uuid4().hex[:8]}.wav"
            return await supabase_service.upload_media(key, wav_bytes, "audio/wav")

    # Slightly calmer speaking rate for Telugu/Hindi clarity
    rate = "-8%" if language in ("te-IN", "hi-IN") else "-4%"
    mp3_bytes = await edge_tts_service.synthesize_mp3(text, language=language, rate=rate)
    if mp3_bytes:
        key = f"tts/voice_cmd_{uuid.uuid4().hex[:8]}.mp3"
        return await supabase_service.upload_media(key, mp3_bytes, "audio/mpeg")
    return None


async def _route_voice_intent_impl(body: VoiceIntentRequest, request: Optional[Request] = None):
    t0 = time.perf_counter()
    lang = body.language
    transcript = body.transcript.strip()

    fam_id, prof, is_demo = _tenant_voice_ctx(request)
    p_info = resolve_persona_names(prof, is_demo=is_demo)
    honorific = p_info["elder_call"].get(lang, p_info["elder_name"])
    parent_name = p_info["parent_name"]
    backup_contact = p_info["backup_contact"]
    child_name = p_info["child_name"]
    elder_city = p_info["elder_city"]
    elder_id = p_info["elder_id"]

    if body.persona == "amma":
        action = _classify_amma(transcript)
        payload: dict[str, Any] = {}

        if action == "SCAM_LOCK":
            child_note_en = f"{child_name} is SAFE. " if child_name else ""
            banner_txt = (
                "SCAM CALL BLOCKED! Never share OTP, UPI, or money with callers claiming to be police or CBI. "
                f"{child_note_en}{parent_name} has been notified immediately."
            )
            if is_demo:
                app_state.amma_phone.scam_blocked = True
                app_state.amma_phone.ringing = False
                app_state.amma_phone.scam_banner_text = banner_txt
            else:
                iso = get_isolated_state(prof)
                ap = iso.setdefault("amma_phone", {})
                ap["scam_blocked"] = True
                ap["ringing"] = False
                ap["scam_banner_text"] = banner_txt
                save_isolated_state(fam_id, iso)
            await register_alert(
                agent_name="KavachScam (Elder Voice Guard)",
                severity=TriageLevel.RED,
                title=f"{p_info['elder_name'].upper()} REPORTED SUSPICIOUS SCAM CALL BY VOICE",
                detail=f"{p_info['elder_name']} reported a suspected scam call: '{transcript}'. Alerted {parent_name}.",
                risk=0.92,
                node_ids=["grandparent_savitri", "caregiver_rahul"] if is_demo else [],
                dispatch_sns=True,
                family_id=fam_id,
            )
            if lang == "hi-IN":
                spoken = f"सावधान {honorific}! यह नकली पुलिस या यूपीआई ठगी कॉल है। कोई ओटीपी या पैसे मत भेजना। मैंने {parent_name} को तुरंत अलर्ट भेज दिया है।"
            elif lang == "te-IN":
                spoken = f"జాగ్రత్త {honorific}! ఇది నకిలీ పోలీసు లేదా యూపీఐ మోసం కాల్. ఎటువంటి ఓటీపీ లేదా డబ్బు పంపకండి. నేను వెంటనే {parent_name} గారికి అలర్ట్ పంపాను."
            else:
                spoken = f"Stop {honorific} — this sounds like a scam call! Do not share any OTP or send money. I have locked the call shield and alerted {parent_name}."
            payload = {"scam_blocked": True}

        elif action == "READ_MEDICINES":
            meds = sqlite_store.list_medications(fam_id, elder_id if is_demo else None)
            spoken = format_meds_for_tts(meds, lang, honorific)
            payload = {"medications": meds}

        elif action == "CHECK_WEATHER":
            lat, lon = resolve_city_coords(elder_city)
            loc, _ = await fetch_weather_and_aqi(lat, lon, elder_city, cache_key=f"voice_wx_{elder_city.lower()}")
            temp = loc.get("temperature_c", 31.0)
            aqi = loc.get("us_aqi", 95)
            hot_tip = (
                "It is very hot outside — please stay indoors and sip cool water."
                if float(temp) >= 36.0
                else "Weather is comfortable — remember to drink a glass of water regularly."
            )
            city_spoken = _localize_city(elder_city, lang)
            if lang == "hi-IN":
                spoken = f"{city_spoken} में अभी तापमान {temp} डिग्री और हवा का स्तर {aqi} है। कृपया आराम करें और पानी पिएँ।"
            elif lang == "te-IN":
                spoken = f"{city_spoken} లో ఇప్పుడు ఉష్ణోగ్రత {temp} డిగ్రీలు, గాలి నాణ్యత {aqi} ఉంది. దయచేసి ఇంట్లోనే ఉండి మంచి నీరు త్రాగండి."
            else:
                spoken = f"In {elder_city} right now, it is {temp} degrees with air quality index {aqi}. {hot_tip}"
            payload = {"temperature_c": temp, "us_aqi": aqi, "city": elder_city}

        elif action == "CALL_HELP":
            notify_who = f"{parent_name} and {backup_contact}" if backup_contact else parent_name
            await register_alert(
                agent_name="VoiceRouter (Elder SOS)",
                severity=TriageLevel.RED,
                title=f"{p_info['elder_name'].upper()} REQUESTED HELP BY VOICE — Alerting {notify_who}",
                detail=f"{p_info['elder_name']} triggered voice help: '{transcript}'. Alerting {notify_who} immediately.",
                risk=0.95,
                node_ids=["grandparent_savitri", "caregiver_rahul"] if is_demo else [],
                dispatch_sns=True,
                family_id=fam_id,
            )
            if lang == "hi-IN":
                spoken = f"घबराइए मत {honorific}। मैंने अभी {notify_who} को संदेश भेज दिया है। मदद आ रही है, आप आराम से बैठिए।"
            elif lang == "te-IN":
                spoken = f"భయపడకండి {honorific}. నేను వెంటనే {notify_who} గారికి సమాచారం పంపాను. సహాయం వస్తోంది, ప్రశాంతంగా కూర్చోండి."
            else:
                spoken = f"Stay calm {honorific}, you are not alone. I have alerted {notify_who} right away. Help is on the way."
            payload = {"emergency_dispatched": True}

        elif action == "MEMORY_ANCHOR":
            sm_res = await smritiguard_agent.answer_memory_anchor(
                family_id=fam_id,
                member_id=elder_id,
                question=transcript,
                language=lang,
                is_demo=is_demo,
            )
            spoken = sm_res["spoken_response"]
            payload = {"smritiguard": True, "audio_url": sm_res.get("audio_url")}
            audio_url = sm_res.get("audio_url") or await _maybe_polly_tts(spoken, lang)
            return {
                "persona": "amma",
                "action": action,
                "spoken_response": spoken,
                "audio_url": audio_url,
                "language": lang,
                "payload": payload,
            }

        elif action == "REPEAT_LAST":
            spoken = body.last_spoken or (
                f"{honorific}, आप कहानी सुनाने, दवाई सुनने, मौसम जानने या मदद बुलाने के लिए बोल सकती हैं।"
                if lang == "hi-IN"
                else f"{honorific}, మీరు కథ చెప్పడానికి, మందులు తెలుసుకోవడానికి, వాతావరణం కోసం లేదా సహాయం కోసం మాట్లాడవచ్చు."
                if lang == "te-IN"
                else f"{honorific}, you can tap the big green circle and say record a story, read my medicines, check the weather, or call for help."
            )

        elif action == "RECORD_STORY":
            if lang == "hi-IN":
                wait_txt = f"{child_name} आपकी कहानी सुनने के लिए तैयार है।" if child_name else "आपका परिवार आपकी कहानी सुनने के लिए तैयार है।"
                spoken = f"बहुत बढ़िया {honorific}! {wait_txt} अब अपनी कहानी सुनाना शुरू कीजिए।"
            elif lang == "te-IN":
                wait_txt = f"{child_name} మీ కథ వినడానికి ఎదురుచూస్తున్నారు." if child_name else "మీ కుటుంబం మీ కథ వినడానికి ఎదురుచూస్తోంది."
                spoken = f"చాలా బాగుంది {honorific}! {wait_txt} ఇప్పుడు మీ కథ చెప్పడం మొదలుపెట్టండి."
            else:
                wait_txt = f"{child_name} is excited to listen to your bedtime story!" if child_name else "Your family would love to hear your story!"
                spoken = f"Wonderful {honorific}! {wait_txt} Tap Start Recording below or speak your memory now."
            payload = {"start_recording": True}

        else:  # CLARIFY_INTENT
            story_target = f" for {child_name}" if child_name else ""
            if lang == "hi-IN":
                spoken = f"मैं सुन रही हूँ {honorific}। आप कह सकती हैं — मेरी दवाई बताओ, मौसम कैसा है, कहानी सुनाओ, या मदद बुलाओ।"
            elif lang == "te-IN":
                spoken = f"నేను వింటున్నాను {honorific}. మీరు నా మందులు చెప్పు, వాతావరణం ఎలా ఉంది, కథ చెప్తాను, లేదా సహాయం కావాలి అని చెప్పవచ్చు."
            else:
                spoken = f"I'm listening, {honorific}. You can say: read my medicines, check the weather, block a scam call, call for help, or tell a story{story_target}."
            payload = {"clarify": True}

        audio_url = await _maybe_polly_tts(spoken, lang)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        await event_bus.publish(
            agent_name="VoiceRouter (Elder)",
            tool_used=f"Voice Intent [{action}]",
            detail=f"Routed {p_info['elder_name']}'s command ('{transcript[:60]}') -> {action} ({lang}).",
            severity=Severity.RED if action == "CALL_HELP" else Severity.GREEN,
            family_id=fam_id,
            latency_ms=elapsed_ms,
            model_tier="voice-intent",
        )
        return {
            "persona": "amma",
            "action": action,
            "spoken_response": spoken,
            "audio_url": audio_url,
            "language": lang,
            "payload": payload,
        }

    # -----------------------------------------------------------------------
    # Persona: Child Early-Reader Picture + Voice Cinema & KidsFit (Isolated!)
    # -----------------------------------------------------------------------
    books_dicts = (
        [b.model_dump() for b in app_state.storybooks]
        if is_demo
        else (get_isolated_state(prof).get("stories", []) if prof else [])
    )
    child_display = child_name or "Buddy"
    elder_display = "Grandma" if is_demo else p_info["elder_name"]
    low = transcript.lower()

    if any(re.search(p, low) for p in AARAV_KIDSFIT_PATTERNS):
        action = "START_KIDSFIT"
        spoken = f"Awesome {child_display}! Let's do some fun stretches together! Stand where the camera can see you!"
        payload = {"open_kidsfit": True}
    elif any(re.search(p, low) for p in AARAV_LIST_PATTERNS):
        action = "LIST_STORIES"
        titles = [str(b.get("title") or "") for b in books_dicts[:5]]
        spoken = (
            f"Here are {elder_display}'s bedtime stories ready for you, {child_display}: {', '.join(titles)}! Just say which one you want to watch!"
            if titles
            else f"No bedtime stories recorded yet for {child_display}. Ask {elder_display} to record a story first!"
        )
        payload = {"titles": titles}
    else:
        matched = _match_story_for_child(transcript, books_dicts)
        if matched:
            action = "PLAY_STORY"
            spoken = f"Yay! Starting {elder_display}'s {matched['title']} bedtime story for you, {child_display}!"
            payload = {
                "story_id": matched["id"],
                "title": matched["title"],
                "movie_url": matched.get("movie_url"),
                "recorded_audio_url": matched.get("recorded_audio_url"),
                "has_real_voice": matched.get("has_real_voice", False),
            }
        else:
            latest = books_dicts[0] if books_dicts else None
            action = "PLAY_LATEST"
            if latest:
                spoken = f"Let's watch {elder_display}'s newest story, {latest['title']}!"
                payload = {
                    "story_id": latest["id"],
                    "title": latest["title"],
                    "movie_url": latest.get("movie_url"),
                    "recorded_audio_url": latest.get("recorded_audio_url"),
                    "has_real_voice": latest.get("has_real_voice", False),
                }
            else:
                spoken = f"Ask {elder_display} to record a brand new bedtime story for you tonight, {child_display}!"
                payload = {}

    audio_url = await _maybe_polly_tts(spoken, "en-IN")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    await event_bus.publish(
        agent_name="VoiceRouter (Child)",
        tool_used=f"Voice Intent [{action}]",
        detail=f"Routed {child_display}'s voice command ('{transcript[:60]}') -> {action}.",
        severity=Severity.GREEN,
        family_id=fam_id,
        latency_ms=elapsed_ms,
        model_tier="voice-intent",
    )
    return {
        "persona": "aarav",
        "action": action,
        "spoken_response": spoken,
        "audio_url": audio_url,
        "language": lang,
        "payload": payload,
    }


@router.post("/route-intent")
async def route_voice_intent(body: VoiceIntentRequest, request: Request):
    """100% Tenant-Isolated, Gender- & Member-Aware Voice Intent Router for Elder Kiosk (/amma) and Child Tablet (/aarav)."""
    return await _route_voice_intent_impl(body, request=request)


@router.post("/route-audio")
async def route_voice_audio(
    request: Request,
    audio: UploadFile = File(...),
    persona: Literal["amma", "aarav"] = Form(default="amma"),
    language: Literal["en-IN", "hi-IN", "te-IN"] = Form(default="en-IN"),
    transcript: str = Form(default=""),
    last_spoken: Optional[str] = Form(default=None),
):
    """Voice intent routing with Groq / Cloudflare Whisper fallback when browser SpeechRecognition is blank."""
    raw = await audio.read()
    final_tx = (transcript or "").strip()
    if not final_tx and raw:
        from services.groq_service import groq_service

        groq_tx = await groq_service.transcribe_audio(
            raw,
            filename=audio.filename or "voice_cmd.webm",
            language=None if not language else language,
        )
        if groq_tx and groq_tx.get("transcript"):
            final_tx = groq_tx["transcript"]
        else:
            w_tx = await transcribe_audio_whisper(raw, filename=audio.filename or "voice_cmd.webm")
            if w_tx:
                final_tx = w_tx
    res = await _route_voice_intent_impl(
        VoiceIntentRequest(
            persona=persona,
            transcript=final_tx,
            language=language,
            last_spoken=last_spoken,
        ),
        request=request,
    )
    res["resolved_transcript"] = final_tx
    return res


class CrossLingualVoiceRAGRequest(BaseModel):
    question: str
    language: Literal["en-IN", "hi-IN", "te-IN"] = "te-IN"


@router.post("/rag-ask")
async def cross_lingual_voice_rag_ask(body: CrossLingualVoiceRAGRequest, request: Request):
    """Cross-Lingual Elder Voice RAG strictly scoped to active family's indexed documents."""
    from rag.engine import rag_engine

    fam_id, _, _ = _tenant_voice_ctx(request)
    rag_res = await rag_engine.query(
        body.question.strip(),
        family_id=fam_id,
        answer_language=body.language,
    )
    spoken_text = rag_res.answer_text
    audio_url = await _maybe_polly_tts(spoken_text, body.language)
    return {
        "question": body.question,
        "language": body.language,
        "rewritten_english_query": rag_res.rewritten_english_query,
        "spoken_response": spoken_text,
        "audio_url": audio_url,
        "rag_grounding": rag_res.model_dump(),
    }
