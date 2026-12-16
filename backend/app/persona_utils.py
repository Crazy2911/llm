from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

IST = timezone(timedelta(hours=5, minutes=30))


def ist_time_slot(now_ist: Optional[datetime] = None) -> tuple[str, dict[str, str], dict[str, str]]:
    """Return IST time-of-day slot, spoken greetings per language, and UI briefing titles."""
    dt = now_ist or datetime.now(IST)
    hr = dt.hour
    if 5 <= hr < 12:
        return (
            "morning",
            {"en-IN": "Good morning", "te-IN": "శుభోదయం", "hi-IN": "सुप्रभात"},
            {"en": "Morning Briefing", "te": "ఉదయపు నివేదిక", "hi": "सुबह की जानकारी"},
        )
    if 12 <= hr < 17:
        return (
            "afternoon",
            {"en-IN": "Good afternoon", "te-IN": "శుభ మధ్యాహ్నం", "hi-IN": "शुभ दोपहर"},
            {"en": "Afternoon Briefing", "te": "మధ్యాహ్న నివేదిక", "hi": "दोपहर की जानकारी"},
        )
    if 17 <= hr < 21:
        return (
            "evening",
            {"en-IN": "Good evening", "te-IN": "శుభ సాయంత్రం", "hi-IN": "शुभ संध्या"},
            {"en": "Evening Briefing", "te": "సాయంత్రపు నివేదిక", "hi": "शाम की जानकारी"},
        )
    return (
        "night",
        {"en-IN": "Good evening", "te-IN": "శుభ రాత్రి", "hi-IN": "शुभ रात्रि"},
        {"en": "Night Briefing", "te": "రాత్రి నివేదిక", "hi": "रात्रि जानकारी"},
    )


def resolve_persona_names(prof: Optional[dict[str, Any]], is_demo: bool) -> dict[str, Any]:
    """Resolve elder/child/parent/caregiver names strictly from active session (zero demo leakage for non-demo)."""
    if is_demo or not prof:
        return {
            "is_demo": True,
            "elder_id": "grandparent_savitri",
            "elder_name": "Savitri Devi",
            "elder_gender": "Female",
            "elder_city": "Vijayawada",
            "elder_call": {"en-IN": "Amma", "hi-IN": "अम्मा", "te-IN": "అమ్మా"},
            "child_id": "child_aarav",
            "child_name": "Aarav",
            "has_child": True,
            "parent_name": "Rahul",
            "backup_contact": "Ramesh Uncle",
        }

    members = prof.get("members") or []
    elder = next((m for m in members if str(m.get("role", "")).lower() == "elder"), None)
    if elder is None and members:
        elder = members[0]
    elder = elder or {}

    elder_name = str(elder.get("name") or prof.get("parent_name") or "Family Member").strip()
    elder_gender = str(elder.get("gender") or "Female").strip()
    elder_city = str(elder.get("city") or prof.get("city") or "your city").strip()
    elder_id = str(elder.get("id") or "member_1")

    if elder_gender.lower() == "male":
        elder_call = {
            "en-IN": elder_name,
            "hi-IN": f"{elder_name} जी",
            "te-IN": f"{elder_name} గారు",
        }
    else:
        elder_call = {
            "en-IN": elder_name,
            "hi-IN": elder_name,
            "te-IN": elder_name,
        }

    child = next((m for m in members if str(m.get("role", "")).lower() == "child"), None)
    child_name = str(child.get("name") or "").strip() if child else ""
    child_id = str(child.get("id") or "") if child else ""

    parent_name = str(prof.get("parent_name") or "your family caregiver").strip()
    cgs = prof.get("caregivers") or []
    backup_contact = str(cgs[0].get("name") or "").strip() if cgs else ""

    return {
        "is_demo": False,
        "elder_id": elder_id,
        "elder_name": elder_name,
        "elder_gender": elder_gender,
        "elder_city": elder_city,
        "elder_call": elder_call,
        "child_id": child_id,
        "child_name": child_name,
        "has_child": bool(child_name),
        "parent_name": parent_name,
        "backup_contact": backup_contact,
    }


def _clean_brand_for_tts(brand: str, lang: str) -> str:
    txt = re.sub(r"\([^)]*\)", "", brand or "").strip()
    if lang == "te-IN":
        txt = re.sub(r"(\d+)\s*mg\b", r"\1 మిల్లీగ్రాములు", txt, flags=re.I)
        txt = re.sub(r"(\d+)\s*mcg\b", r"\1 మైక్రోగ్రాములు", txt, flags=re.I)
    elif lang == "hi-IN":
        txt = re.sub(r"(\d+)\s*mg\b", r"\1 मिलीग्राम", txt, flags=re.I)
        txt = re.sub(r"(\d+)\s*mcg\b", r"\1 माइक्रोग्राम", txt, flags=re.I)
    return re.sub(r"\s+", " ", txt).strip()


def format_meds_for_tts(meds: list[dict[str, Any]], lang: str, honorific: str) -> str:
    """Format active medication checklist into natural, pause-friendly spoken prose per language."""
    if not meds:
        if lang == "hi-IN":
            return f"{honorific}, अभी कोई दवाई दर्ज नहीं है। जब डॉक्टर प्रिस्क्रिप्शन या विज़िट जोड़ें, तब मैं आपको समय पर याद दिलाऊँगी।"
        if lang == "te-IN":
            return f"{honorific}, ఇంకా ఎటువంటి మందులు నమోదు చేయబడలేదు. ప్రిస్క్రిప్షన్ లేదా డాక్టర్ వివరాలను జతచేసిన తర్వాత నేను మీకు గుర్తు చేస్తాను."
        return f"{honorific}, no medicines have been added yet. Once a prescription or doctor visit is logged, I will read your schedule here."

    slot_te = {"Morning": "ఉదయం", "Afternoon": "మధ్యాహ్నం", "Night": "రాత్రి"}
    slot_hi = {"Morning": "सुबह", "Afternoon": "दोपहर", "Night": "रात"}

    clauses: list[str] = []
    for m in meds[:5]:
        slots = m.get("slots") or ["Morning"]
        clean_brand = _clean_brand_for_tts(str(m.get("brand_name") or ""), lang)
        if lang == "te-IN":
            slot_txt = " మరియు ".join(slot_te.get(s, "ఉదయం") for s in slots)
            clauses.append(f"{slot_txt} {clean_brand} వేసుకోవాలి")
        elif lang == "hi-IN":
            slot_txt = " और ".join(slot_hi.get(s, "सुबह") for s in slots)
            clauses.append(f"{slot_txt} {clean_brand} लेनी है")
        else:
            slot_txt = " and ".join(slots)
            clauses.append(f"{clean_brand} in the {slot_txt}")

    joined = ". ".join(clauses)
    if lang == "te-IN":
        return f"{honorific}, ఈరోజు మీరు వేసుకోవాల్సిన మందులు ఇవి. {joined}. దయచేసి సరిపడా మంచి నీరు త్రాగండి."
    if lang == "hi-IN":
        return f"{honorific}, आज आपकी दवाइयाँ इस प्रकार हैं। {joined}। कृपया पानी ज़रूर पिएँ।"
    return f"{honorific}, here are today's medicines: {joined}. Please remember to drink enough water."
