from __future__ import annotations

import re
import time
from typing import Any, Literal, Optional

from fastapi import APIRouter, File, Form, UploadFile
from pydantic import BaseModel

from app.agents.vayudisaster import vayu_disaster_agent
from app.clients.cloudflare_ai import transcribe_audio_whisper
from app.events import event_bus
from app.graph.seed import app_state
from app.orchestrator.triage import register_alert
from app.providers.factory import providers
from app.providers.fallback import with_fallback
from app.schemas import Severity, TriageLevel

router = APIRouter(prefix="/api/voice", tags=["voice-router"])


class VoiceIntentRequest(BaseModel):
    persona: Literal["amma", "aarav"]
    transcript: str
    language: Literal["en-IN", "hi-IN", "te-IN"] = "en-IN"
    last_spoken: Optional[str] = None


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
            r"\bhelp\b", r"\bemergency\b", r"\bfell\b", r"\bfall\b", r"\bcall\s+rahul\b",
            r"\bdoctor\b", r"\bsos\b", r"\bpain\b", r"\bdizzy\b",
            r"bachao", r"madad", r"बचाओ", r"मदद", r"राहुल",
            r"సహాయం", r"రాహుల్", r"పడిపోయాను", r"sahayam",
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
            r"\bstory\b", r"\brecord\b", r"\btell\b", r"\bmemory\b", r"\baarav\b", r"\bkatha\b", r"\bbedtime\b",
            r"kahani", r"कहानी", r"सुना",
            r"కథ", r"చెప్తా", r"ఆరవ్",
        ],
    ),
]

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
    return "CLARIFY_INTENT"


def _match_story_for_aarav(text: str) -> Optional[dict[str, Any]]:
    low = text.strip().lower()
    books = app_state.storybooks
    if not books:
        return None

    # Token overlap fuzzy matching against title & narration text
    q_tokens = [t for t in re.findall(r"[a-z0-9]{3,}", low) if t not in {"play", "story", "grandma", "movie", "amma", "the", "for", "please", "want", "hear", "watch"}]
    best_book = None
    best_score = 0
    for b in books:
        title_low = b.title.lower()
        narr_low = b.narration_text.lower()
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
        return best_book.model_dump()
    return None


async def _maybe_polly_tts(text: str, language: str) -> Optional[str]:
    """
    Indic Voice TTS:
      - Optional Sarvam Bulbul V4 Flash when SARVAM_API_KEY is configured
      - Zero-config default: Edge-TTS (te-IN-ShrutiNeural, hi-IN-SwaraNeural, en-IN-NeerjaNeural)
    """
    import uuid
    from services.sarvam_service import sarvam_service
    from services.supabase_service import supabase_service
    from services.tts_service import edge_tts_service

    if sarvam_service.is_configured:
        wav_bytes = await sarvam_service.synthesize_bulbul(text, language=language)
        if wav_bytes:
            key = f"tts/voice_cmd_{uuid.uuid4().hex[:8]}.wav"
            return await supabase_service.upload_media(key, wav_bytes, "audio/wav")

    mp3_bytes = await edge_tts_service.synthesize_mp3(text, language=language)
    if mp3_bytes:
        key = f"tts/voice_cmd_{uuid.uuid4().hex[:8]}.mp3"
        return await supabase_service.upload_media(key, mp3_bytes, "audio/mpeg")
    return None


@router.post("/route-intent")
async def route_voice_intent(body: VoiceIntentRequest):
    """
    100% Voice-Driven Intent Router for Grandma (/amma) and Aarav (/aarav).
    Supports English, Hindi, and Telugu natural spoken commands and returns both
    the executable UI action and a warm, concise audible confirmation response.
    """
    t0 = time.perf_counter()
    lang = body.language
    transcript = body.transcript.strip()

    if body.persona == "amma":
        action = _classify_amma(transcript)
        payload: dict[str, Any] = {}

        if action == "SCAM_LOCK":
            app_state.amma_phone.scam_blocked = True
            app_state.amma_phone.ringing = False
            app_state.amma_phone.scam_banner_text = (
                "SCAM CALL BLOCKED! Never share OTP, UPI, or money with callers claiming to be police or CBI. "
                "Aarav is SAFE. Rahul has been notified immediately."
            )
            await register_alert(
                agent_name="KavachScam (Amma Voice Guard)",
                severity=TriageLevel.RED,
                title="AMMA REPORTED SUSPICIOUS SCAM CALL BY VOICE",
                detail=f"Savitri Devi reported a suspected scam/police/UPI call: '{transcript}'. KavachScam shield locked Amma's Phone.",
                risk=0.92,
                node_ids=["grandparent_savitri", "caregiver_rahul"],
                dispatch_sns=True,
            )
            if lang == "hi-IN":
                spoken = "सावधान अम्मा! यह नकली पुलिस या यूपीआई ठगी कॉल है। कोई ओटीपी या पैसे मत भेजना। मैंने राहुल को तुरंत अलर्ट भेज दिया है।"
            elif lang == "te-IN":
                spoken = "జాగ్రత్త అమ్మా! ఇది నకిలీ పోలీసు లేదా యూపీఐ మోసం కాల్. ఎటువంటి ఓటీపీ లేదా డబ్బు పంపకండి. నేను వెంటనే రాహుల్‌కు అలర్ట్ పంపాను."
            else:
                spoken = "Stop Amma — this sounds like a scam call! Do not share any OTP or send money. I have locked the call shield and alerted Rahul."
            payload = {"scam_blocked": True}

        elif action == "READ_MEDICINES":
            rems = app_state.amma_phone.reminders or [
                {"time": "Morning", "label": "Telma 40mg and Glycomet 500mg after breakfast"},
                {"time": "Night", "label": "Glycomet 500mg after dinner"},
            ]
            med_summary = "; ".join(f"{r['time']}: {r['label']}" for r in rems[:3])
            if lang == "hi-IN":
                spoken = f"अम्मा, आज की दवाइयाँ हैं: {med_summary}। कृपया पानी ज़रूर पिएँ।"
            elif lang == "te-IN":
                spoken = f"అమ్మా, ఈరోజు మీ మందులు: {med_summary}. దయచేసి మంచి నీరు త్రాగండి."
            else:
                spoken = f"Amma, here are today's medicines: {med_summary}. Remember not to take duplicate water pills."
            payload = {"reminders": rems}

        elif action == "CHECK_WEATHER":
            vayu = app_state.last_vayu_status
            if not vayu:
                vayu = await vayu_disaster_agent.check_hazards(demo_heat_override=False)
            loc = vayu.get("parent_location", {})
            temp = loc.get("temperature_c", 31.4)
            aqi = loc.get("us_aqi", 150)
            hot_tip = (
                "It is very hot outside — please stay indoors and sip cool electrolyte water."
                if float(temp) >= 36.0
                else "Weather is pleasant — remember to drink a glass of water regularly."
            )
            if lang == "hi-IN":
                spoken = f"विजयवाड़ा में अभी तापमान {temp} डिग्री और हवा का स्तर {aqi} है। कृपया घर के अंदर आराम करें और पानी पिएँ।"
            elif lang == "te-IN":
                spoken = f"విజయవాడలో ఇప్పుడు ఉష్ణోగ్రత {temp} డిగ్రీలు, గాలి నాణ్యత {aqi} ఉంది. దయచేసి ఇంట్లోనే ఉండి మంచి నీరు త్రాగండి."
            else:
                spoken = f"In Vijayawada right now, it is {temp} degrees with air index {aqi}. {hot_tip}"
            payload = {"temperature_c": temp, "us_aqi": aqi, "city": loc.get("city", "Vijayawada")}

        elif action == "CALL_HELP":
            await register_alert(
                agent_name="VoiceRouter (Amma SOS)",
                severity=TriageLevel.RED,
                title="AMMA REQUESTED HELP BY VOICE — Calling Rahul & Ramesh Uncle",
                detail=f"Savitri Devi triggered voice help on Amma's Phone: '{transcript}'. Alerting Rahul and Ramesh Uncle immediately.",
                risk=0.95,
                node_ids=["grandparent_savitri", "caregiver_rahul", "caregiver_ramesh"],
                dispatch_sns=True,
            )
            if lang == "hi-IN":
                spoken = "घबराइए मत अम्मा। मैंने अभी राहुल और रमेश अंकल को संदेश भेज दिया है। मदद आ रही है, आप आराम से बैठिए।"
            elif lang == "te-IN":
                spoken = "భయపడకండి అమ్మా. నేను వెంటనే రాహుల్‌కు మరియు రమేష్ అంకుల్‌కు సమాచారం పంపాను. సహాయం వస్తోంది, ప్రశాంతంగా కూర్చోండి."
            else:
                spoken = "Stay calm Amma, you are not alone. I have alerted Rahul and Ramesh Uncle right away. Help is on the way."
            payload = {"emergency_dispatched": True}

        elif action == "REPEAT_LAST":
            spoken = body.last_spoken or (
                "अम्मा, आप कहानी सुनाने, दवाई सुनने, मौसम जानने या मदद बुलाने के लिए बोल सकती हैं।"
                if lang == "hi-IN"
                else "అమ్మా, మీరు కథ చెప్పడానికి, మందులు తెలుసుకోవడానికి, వాతావరణం కోసం లేదా సహాయం కోసం మాట్లాడవచ్చు."
                if lang == "te-IN"
                else "Amma, you can tap the big green circle and say record a story, read my medicines, check the weather, or call for help."
            )

        elif action == "RECORD_STORY":
            if lang == "hi-IN":
                spoken = "बहुत बढ़िया अम्मा! आरव आपकी कहानी सुनने के लिए तैयार है। अब आप अपनी कहानी सुनाना शुरू कीजिए।"
            elif lang == "te-IN":
                spoken = "చాలా బాగుంది అమ్మా! ఆరవ్ మీ కథ వినడానికి ఎదురుచూస్తున్నాడు. ఇప్పుడు మీ కథ చెప్పడం మొదలుపెట్టండి."
            else:
                spoken = "Wonderful Amma! Aarav is excited for tonight's bedtime story. Please start speaking your memory now."
            payload = {"start_recording": True}

        else:  # CLARIFY_INTENT (never blindly default every tap to Aarav's story!)
            if lang == "hi-IN":
                spoken = "मैं सुन रही हूँ अम्मा। आप कह सकती हैं — मेरी दवाई बताओ, मौसम कैसा है, कहानी सुनाओ, या मदद बुलाओ।"
            elif lang == "te-IN":
                spoken = "నేను వింటున్నాను అమ్మా. మీరు నా మందులు చెప్పు, వాతావరణం ఎలా ఉంది, కథ చెప్తాను, లేదా సహాయం కావాలి అని చెప్పవచ్చు."
            else:
                spoken = "I'm listening, Amma. You can say: read my medicines, check the weather, block a scam call, call for help, or tell a story for Aarav."
            payload = {"clarify": True}

        audio_url = await _maybe_polly_tts(spoken, lang)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        await event_bus.publish(
            agent_name="VoiceRouter (Amma)",
            tool_used=f"Voice Intent [{action}]",
            detail=f"Routed Amma's spoken command ('{transcript[:60]}') -> {action} ({lang}).",
            severity=Severity.RED if action == "CALL_HELP" else Severity.GREEN,
            node_ids=["grandparent_savitri"],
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
    # Persona: Aarav (Child Early-Reader Picture + Voice Cinema & KidsFit)
    # -----------------------------------------------------------------------
    low = transcript.lower()
    if any(re.search(p, low) for p in AARAV_KIDSFIT_PATTERNS):
        action = "START_KIDSFIT"
        spoken = "Awesome Aarav! Let's do some fun stretches together! Stand where the camera can see you!"
        payload = {"open_kidsfit": True}
    elif any(re.search(p, low) for p in AARAV_LIST_PATTERNS):
        action = "LIST_STORIES"
        titles = [b.title for b in app_state.storybooks[:5]]
        spoken = f"Here are Grandma's bedtime stories ready for you, Aarav: {', '.join(titles)}! Just say which one you want to watch!"
        payload = {"titles": titles}
    else:
        matched = _match_story_for_aarav(transcript)
        if matched:
            action = "PLAY_STORY"
            spoken = f"Yay! Starting Grandma's {matched['title']} bedtime story for you, Aarav!"
            payload = {
                "story_id": matched["id"],
                "title": matched["title"],
                "movie_url": matched.get("movie_url"),
                "recorded_audio_url": matched.get("recorded_audio_url"),
                "has_real_voice": matched.get("has_real_voice", False),
            }
        else:
            latest = app_state.storybooks[0].model_dump() if app_state.storybooks else None
            action = "PLAY_LATEST"
            if latest:
                spoken = f"Let's watch Grandma's newest story, {latest['title']}!"
                payload = {
                    "story_id": latest["id"],
                    "title": latest["title"],
                    "movie_url": latest.get("movie_url"),
                    "recorded_audio_url": latest.get("recorded_audio_url"),
                    "has_real_voice": latest.get("has_real_voice", False),
                }
            else:
                spoken = "Ask Grandma to record a brand new bedtime story for you tonight!"
                payload = {}

    audio_url = await _maybe_polly_tts(spoken, "en-IN")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    await event_bus.publish(
        agent_name="VoiceRouter (Aarav)",
        tool_used=f"Voice Intent [{action}]",
        detail=f"Routed Aarav's voice command ('{transcript[:60]}') -> {action}.",
        severity=Severity.GREEN,
        node_ids=["child_aarav"],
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


@router.post("/route-audio")
async def route_voice_audio(
    audio: UploadFile = File(...),
    persona: Literal["amma", "aarav"] = Form(default="amma"),
    language: Literal["en-IN", "hi-IN", "te-IN"] = Form(default="en-IN"),
    transcript: str = Form(default=""),
    last_spoken: Optional[str] = Form(default=None),
):
    """
    Voice intent routing with Cloudflare Workers AI `@cf/openai/whisper` fallback
    when browser SpeechRecognition returned an empty transcript.
    """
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
    res = await route_voice_intent(
        VoiceIntentRequest(
            persona=persona,
            transcript=final_tx,
            language=language,
            last_spoken=last_spoken,
        )
    )
    res["resolved_transcript"] = final_tx
    return res


class CrossLingualVoiceRAGRequest(BaseModel):
    question: str
    language: Literal["en-IN", "hi-IN", "te-IN"] = "te-IN"


@router.post("/rag-ask")
async def cross_lingual_voice_rag_ask(body: CrossLingualVoiceRAGRequest):
    """
    Cross-Lingual Elder Voice RAG (/amma/):
      Speak Telugu/Hindi -> Rewrite to English -> Hybrid Qdrant Search over English Prescriptions/Schemes/Advisories ->
      Answer in natural spoken Telugu/Hindi via Edge-TTS (te-IN-ShrutiNeural / hi-IN-SwaraNeural / en-IN-NeerjaNeural) +
      Return exact English source snippet card as proof!
    """
    from rag.engine import rag_engine

    rag_res = await rag_engine.query(
        body.question.strip(),
        family_id="demo_kanuru_family",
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
