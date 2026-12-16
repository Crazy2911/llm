from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

from agents.doses_scribe import doses_scribe_agent
from agents.kutumbvault import kutumbvault_agent
from agents.labpulse import labpulse_agent
from agents.smritiguard import smritiguard_agent
from app.agents.sarkarihaq import sarkari_haq_agent
from app.clients.open_meteo import fetch_weather_and_aqi
from app.config import settings
from rag.engine import rag_engine


CITY_COORDS: dict[str, tuple[float, float]] = {
    "vijayawada": (16.5062, 80.6480),
    "kanuru": (16.5062, 80.6480),
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "mumbai": (19.0760, 72.8777),
    "pune": (18.5204, 73.8567),
    "delhi": (28.6139, 77.2090),
    "kochi": (9.9312, 76.2673),
    "visakhapatnam": (17.6868, 83.2185),
}


def resolve_city_coords(city: str) -> tuple[float, float]:
    low = (city or "").strip().lower()
    for k, coords in CITY_COORDS.items():
        if k in low:
            return coords
    return (17.3850, 78.4867)


class MorningBriefingAgent:
    """
    Module 15: Proactive Morning Family Briefing (GET /api/briefing/daily?lang=en|te|hi)
    Runs concurrent asyncio.gather() sweep across doses, refills, labs, policy expiries,
    live Open-Meteo weather/AQI, matched schemes, and SmritiGuard alerts.
    Strictly isolated per family_id (zero Sharma leakage when is_demo == False).
    """

    async def generate_daily_briefing(
        self,
        *,
        family_id: str,
        family_name: str,
        members: list[dict[str, Any]],
        is_demo: bool = True,
        lang: str = "en",
        include_audio: bool = False,
    ) -> dict[str, Any]:
        lang_map = {"en": "en-IN", "te": "te-IN", "hi": "hi-IN", "en-IN": "en-IN", "te-IN": "te-IN", "hi-IN": "hi-IN"}
        bcp_lang = lang_map.get(lang, "en-IN")

        # Determine member cities dynamically
        cities = list(dict.fromkeys((m.get("city") or "").strip() for m in members if (m.get("city") or "").strip()))
        if not cities:
            cities = ["Vijayawada", "Bengaluru"] if is_demo else ["Hyderabad"]

        async def _wx_for_city(c: str) -> dict[str, Any]:
            lat, lon = resolve_city_coords(c)
            wx, _ = await fetch_weather_and_aqi(lat, lon, c, cache_key=f"brief_{c.lower()}")
            return {"city": c, "temperature_c": wx.get("temperature_c"), "us_aqi": wx.get("us_aqi"), "pm2_5": wx.get("pm2_5")}

        # Concurrent multi-agent sweep via asyncio.gather()
        weather_coros = [_wx_for_city(c) for c in cities[:3]]
        elder_id = next((str(m.get("id")) for m in members if m.get("role") == "elder"), "grandparent_savitri" if is_demo else "all")

        doses_data = doses_scribe_agent.get_today_doses(family_id=family_id)
        vault_radar = kutumbvault_agent.get_expiries_and_radar(family_id=family_id)
        labs_data, smriti_data, schemes, *weather_list = await asyncio.gather(
            labpulse_agent.get_trends(family_id=family_id, member_id=elder_id),
            smritiguard_agent.get_caregiver_alerts(family_id=family_id),
            sarkari_haq_agent.match_schemes(members=members if not is_demo else None, is_demo=is_demo),
            *weather_coros,
        )

        from app.persona_utils import ist_time_slot, resolve_persona_names

        slot_key, greet_map, title_map = ist_time_slot()
        p_info = resolve_persona_names({"members": members, "family_name": family_name}, is_demo=is_demo)

        # Build concise human-readable briefing highlights
        highlights: list[dict[str, str]] = []
        if doses_data["total_doses"] > 0:
            highlights.append(
                {
                    "category": "Medications",
                    "severity": "AMBER" if doses_data["refill_alerts"] else "GREEN",
                    "text": (
                        f"{doses_data['taken_doses']}/{doses_data['total_doses']} doses logged today"
                        + (
                            f"; {len(doses_data['refill_alerts'])} low-stock refill alert(s): "
                            + ", ".join(r["brand_name"] for r in doses_data["refill_alerts"][:3])
                            if doses_data["refill_alerts"]
                            else "."
                        )
                    ),
                }
            )
        elif not is_demo:
            highlights.append(
                {
                    "category": "Medications",
                    "severity": "GREEN",
                    "text": "No medicines scheduled yet — upload a prescription or log a doctor visit to start tracking.",
                }
            )
        if labs_data.get("abnormal_alerts"):
            highlights.append(
                {
                    "category": "Lab Trends",
                    "severity": "AMBER",
                    "text": "; ".join(labs_data["abnormal_alerts"][:2]),
                }
            )
        if vault_radar.get("expiring_within_30_days") or vault_radar.get("missing_nominee_alerts"):
            highlights.append(
                {
                    "category": "Vault Radar",
                    "severity": "AMBER",
                    "text": (
                        f"{len(vault_radar['expiring_within_30_days'])} policy renewal(s) due within 30 days; "
                        f"{len(vault_radar['missing_nominee_alerts'])} document(s) missing nominee."
                    ),
                }
            )
        if smriti_data.get("repetition_clusters"):
            highlights.append(
                {
                    "category": "SmritiGuard",
                    "severity": "AMBER",
                    "text": f"Logged {smriti_data['total_logs']} memory check-in(s) ({smriti_data['sundowning_count']} evening sundowning notes).",
                }
            )
        for wx in weather_list:
            highlights.append(
                {
                    "category": f"Weather · {wx['city']}",
                    "severity": "AMBER" if float(wx.get("temperature_c") or 0) >= 38 or int(wx.get("us_aqi") or 0) >= 150 else "GREEN",
                    "text": f"{wx['temperature_c']}°C · US AQI {wx['us_aqi']} (PM2.5 {wx['pm2_5']} µg/m³).",
                }
            )
        if schemes:
            highlights.append(
                {
                    "category": "Schemes",
                    "severity": "GREEN",
                    "text": f"{len(schemes)} eligible government scheme(s) matched (top: {schemes[0].get('title', '')}).",
                }
            )

        # Ground recommendations in public RAG guidelines using ONLY actual family conditions/meds when non-demo
        cond_terms = " ".join(c for m in members for c in (m.get("conditions") or []))
        med_terms = " ".join(
            f"{m.get('generic_salt', '')} {m.get('brand_name', '')}"
            for m in (doses_data.get("medications") or [])[:4]
        )
        if is_demo:
            cond_terms = cond_terms or "Hypertension Type 2 Diabetes"
            med_terms = med_terms or "Furosemide Metformin Telmisartan"
        rag_q = (
            f"Daily Indian senior care precautions for {cond_terms or 'senior wellness hydration'} {med_terms} "
            "ICMR-NIN low sodium balanced diet Ayushman Bharat Vaya Vandana"
        )
        rag_res = await rag_engine.query(
            rag_q,
            family_id=family_id,
            corpus_types=["medical_drugs", "lab_references", "nutrition_icmr", "govt_schemes", "dementia_care"],
            answer_language=bcp_lang,
        )

        # Localize highlight categories & time-synced spoken summary cleanly for EN / TE / HI
        dose_phrase_te = (
            f"ఈరోజు {doses_data['taken_doses']}/{doses_data['total_doses']} మందులు నమోదయ్యాయి, "
            if doses_data["total_doses"] > 0
            else "ఇంకా మందులు జతచేయబడలేదు, "
        )
        dose_phrase_hi = (
            f"आज {doses_data['taken_doses']}/{doses_data['total_doses']} दवाइयाँ दर्ज हैं, "
            if doses_data["total_doses"] > 0
            else "अभी कोई दवाई दर्ज नहीं है, "
        )
        if bcp_lang == "te-IN":
            cat_map = {
                "Medications": "మందులు (Medications)",
                "Lab Trends": "ల్యాబ్ ఫలితాలు (Lab Trends)",
                "Vault Radar": "పాలసీ రెన్యూవల్ (Vault Radar)",
                "SmritiGuard": "స్మృతిగార్డ్ (Memory Care)",
                "Schemes": "ప్రభుత్వ పథకాలు (Schemes)",
            }
            for h in highlights:
                h["category"] = cat_map.get(h["category"], h["category"].replace("Weather ·", "వాతావరణం ·"))
            spoken_summary = (
                f"{greet_map['te-IN']} {family_name}! {dose_phrase_te}"
                f"{len(schemes)} ప్రభుత్వ పథకాలు అందుబాటులో ఉన్నాయి. "
                + (f"{weather_list[0]['city']} ఉష్ణోగ్రత {weather_list[0]['temperature_c']}°C (AQI {weather_list[0]['us_aqi']})." if weather_list else "")
            )
        elif bcp_lang == "hi-IN":
            cat_map = {
                "Medications": "दवाइयाँ (Medications)",
                "Lab Trends": "लैब रिपोर्ट (Lab Trends)",
                "Vault Radar": "पॉलिसी रिन्यूअल (Vault Radar)",
                "SmritiGuard": "स्मृतिगार्ड (Memory Care)",
                "Schemes": "सरकारी योजनाएँ (Schemes)",
            }
            for h in highlights:
                h["category"] = cat_map.get(h["category"], h["category"].replace("Weather ·", "मौसम ·"))
            spoken_summary = (
                f"{greet_map['hi-IN']} {family_name}! {dose_phrase_hi}"
                f"{len(schemes)} सरकारी योजनाएँ पात्र हैं। "
                + (f"{weather_list[0]['city']} तापमान {weather_list[0]['temperature_c']}°C (AQI {weather_list[0]['us_aqi']})।" if weather_list else "")
            )
        else:
            spoken_summary = f"{greet_map['en-IN']} {family_name}! " + " ".join(h["text"] for h in highlights[:3])

        audio_url = None
        if include_audio:
            from app.routers.voice import _maybe_polly_tts

            audio_url = await _maybe_polly_tts(spoken_summary[:500], bcp_lang)

        return {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "time_slot": slot_key,
            "briefing_title": title_map.get(lang[:2] if lang[:2] in title_map else "en", "Family Briefing"),
            "greeting": greet_map.get(bcp_lang, "Hello"),
            "family_id": family_id,
            "family_name": family_name,
            "elder_name": p_info["elder_name"],
            "is_demo": is_demo,
            "language": bcp_lang,
            "spoken_summary": spoken_summary,
            "audio_url": audio_url,
            "highlights": highlights,
            "weather_by_city": weather_list,
            "doses_summary": {
                "taken": doses_data["taken_doses"],
                "total": doses_data["total_doses"],
                "refill_alerts": len(doses_data["refill_alerts"]),
            },
            "vault_alerts_count": len(vault_radar["expiring_within_30_days"]) + len(vault_radar["missing_nominee_alerts"]),
            "rag_grounding": rag_res.model_dump(),
        }


briefing_agent = MorningBriefingAgent()
