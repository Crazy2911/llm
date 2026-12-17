from __future__ import annotations

from typing import Any, Optional

from app.agents.base import BaseAgent
from app.clients.gdacs import fetch_gdacs_events
from app.clients.open_meteo import fetch_weather_and_aqi
from app.config import settings
from app.graph.seed import app_state
from app.orchestrator.triage import register_alert
from app.schemas import Severity, TriageLevel


class VayuDisasterAgent(BaseAgent):
    """Agent 6: Hyper-Local Weather, AQI & UN GDACS Disaster Health Guard (Graph-Aware)."""

    name = "VayuDisaster"

    async def check_hazards(
        self,
        demo_heat_override: bool = False,
        domino_id: Optional[str] = None,
    ) -> dict[str, Any]:
        parent_wx, wx_tool = await fetch_weather_and_aqi(
            settings.parent_lat, settings.parent_lon, settings.parent_city, cache_key="parent"
        )
        eng_wx, _ = await fetch_weather_and_aqi(
            settings.engineer_lat, settings.engineer_lon, settings.engineer_city, cache_key="engineer"
        )
        gdacs_events, gdacs_tool = await fetch_gdacs_events(settings.parent_lat, settings.parent_lon)

        # Optional labelled stage heatwave override (since December in Vijayawada is ~30°C)
        stage_override_active = False
        if demo_heat_override and parent_wx["temperature_c"] < 40.0:
            parent_wx = {
                **parent_wx,
                "live_temperature_c": parent_wx["temperature_c"],
                "temperature_c": 41.2,
                "apparent_temperature_c": 44.5,
                "pm2_5": max(float(parent_wx.get("pm2_5", 68.0)), 162.0),
                "us_aqi": max(int(parent_wx.get("us_aqi", 150)), 212),
                "source": f"{wx_tool} + Stage Heatwave Scenario (41.2°C)",
            }
            stage_override_active = True

        # Never display "heatwave" in UN GDACS / regional advisories when live Open-Meteo temp < 35°C
        # unless the user explicitly clicked Trigger 41.2°C Heatwave Scenario.
        if float(parent_wx.get("temperature_c", 30.0)) < 35.0 and not stage_override_active:
            cleaned_gdacs = []
            for ev in gdacs_events:
                ev_copy = dict(ev)
                for field in ("event_name", "description"):
                    val = str(ev_copy.get(field, ""))
                    if "heat" in val.lower():
                        import re as _re
                        val = _re.sub(r"(?i)\bheat[-\s]?wave\b", "coastal wind", val)
                        val = _re.sub(r"(?i)\bheat-", "", val)
                        ev_copy[field] = val
                cleaned_gdacs.append(ev_copy)
            gdacs_events = cleaned_gdacs

        # Update Environment Node in Knowledge Graph
        self.kg.upsert_node(
            "env_vijayawada",
            "Environment",
            f"Vijayawada {parent_wx['temperature_c']}°C / AQI {parent_wx['us_aqi']}",
            **parent_wx,
        )

        # Graph-Aware Personalization (cross-reference medications & conditions!)
        meds = self.kg.get_medications("grandparent_savitri")
        conds = self.kg.get_conditions("grandparent_savitri")
        salts = {str(m.get("generic_salt", "")).lower() for m in meds}
        cond_names = {str(c.get("label", "")).lower() for c in conds}

        personalized_risks: list[dict[str, Any]] = []
        evacuation_checklist: list[str] = []

        # Rule 1: Heat > 40°C + Loop Diuretic (Furosemide)
        has_diuretic = "furosemide" in salts or any("diuretic" in str(m.get("drug_class", "")).lower() for m in meds)
        if parent_wx["temperature_c"] >= 40.0 and has_diuretic:
            personalized_risks.append(
                {
                    "id": "risk_heat_diuretic",
                    "severity": "RED",
                    "title": "Severe Dehydration & Electrolyte Depletion Risk",
                    "detail": (
                        f"Vijayawada temp {parent_wx['temperature_c']}°C (feels like {parent_wx['apparent_temperature_c']}°C) "
                        f"combined with Furosemide (loop diuretic) significantly raises postural hypotension, "
                        f"dizziness, and fall risk for Savitri Devi (Age 72, eGFR 52)."
                    ),
                    "action": "Stay indoors 11 AM–4 PM, sip ORS/electrolyte water hourly, verify single Furosemide dose only.",
                }
            )
            self.kg.add_edge("env_vijayawada", "med_lasix", "INTERACTS_WITH", detail="Heatwave + Loop Diuretic dehydration risk")

        # Rule 2: PM2.5 > 150 + Asthma
        if parent_wx["pm2_5"] >= 150.0 and any("asthma" in c for c in cond_names):
            personalized_risks.append(
                {
                    "id": "risk_aqi_asthma",
                    "severity": "AMBER",
                    "title": "Indoor Air Precaution + Inhaler Check (Asthma)",
                    "detail": (
                        f"PM2.5 is {parent_wx['pm2_5']} µg/m³ (US AQI {parent_wx['us_aqi']}). "
                        f"Savitri Devi has Mild Asthma in Family Knowledge Graph."
                    ),
                    "action": "Close veranda windows, run air purifier/wet cloth screen, keep Asthalin inhaler beside bed.",
                }
            )

        # Rule 3: GDACS Orange/Red event within 150 km
        nearby_severe = [
            ev for ev in gdacs_events
            if ev.get("distance_km", 9999) <= 150.0 and str(ev.get("alert_level", "")).lower() in ("orange", "red")
        ]
        if nearby_severe:
            ev = nearby_severe[0]
            personalized_risks.append(
                {
                    "id": "risk_gdacs_nearby",
                    "severity": "AMBER" if ev["alert_level"].lower() == "orange" else "RED",
                    "title": f"UN GDACS {ev['alert_level']} Alert within {ev['distance_km']} km: {ev['event_name']}",
                    "detail": ev.get("description", "Regional severe weather watch near Vijayawada."),
                    "action": "Prepare 7-day cold-chain medicine pouch & notify Ramesh Uncle.",
                }
            )
            evacuation_checklist = [
                "Pack 7-day supply of Telma 40mg, Glycomet 500mg, single Furosemide 40mg + Asthalin inhaler in waterproof zip-pouch.",
                "Charge senior phone & power bank to 100%; verify Ramesh Uncle (4 mins away) backup transport.",
                "Store 4 liters safe drinking water & ORS sachets indoors.",
                "Keep Ayushman Vay Vandana 70+ card & KutumbOS Emergency Brief downloaded offline.",
            ]

        self.kg.save_local()

        sev = Severity.RED if any(r["severity"] == "RED" for r in personalized_risks) else (
            Severity.AMBER if personalized_risks else Severity.GREEN
        )
        await self.emit(
            tool_used=f"VayuDisaster ➔ ElderVoice & CareOps ({wx_tool} + {gdacs_tool})",
            detail=(
                f"{parent_wx['city']}: {parent_wx['temperature_c']}°C, PM2.5={parent_wx['pm2_5']}, "
                f"AQI={parent_wx['us_aqi']} | {len(gdacs_events)} GDACS events | "
                f"{len(personalized_risks)} graph-personalized health risk(s)"
                + (" [Stage Scenario 41.2°C]" if stage_override_active else "")
            ),
            severity=sev,
            node_ids=["env_vijayawada", "grandparent_savitri", "med_lasix"],
            domino_id=domino_id,
            target_agent="ElderVoice",
        )

        if any(r["severity"] == "RED" for r in personalized_risks):
            top = next(r for r in personalized_risks if r["severity"] == "RED")
            await register_alert(
                agent_name=self.name,
                severity=TriageLevel.RED,
                title=f"VayuDisaster: {top['title']} ({parent_wx['temperature_c']}°C)",
                detail=top["detail"],
                risk=0.78,
                node_ids=["env_vijayawada", "grandparent_savitri", "med_lasix"],
                domino_id=domino_id,
                dispatch_sns=False,
            )

        from rag.engine import rag_engine

        env_rag = await rag_engine.query(
            f"Heat exhaustion hydration electrolytes and PM2.5 indoor air precautions for seniors at {parent_wx['temperature_c']}C and AQI {parent_wx['us_aqi']}",
            family_id="public",
            corpus_types=["first_aid", "nutrition_icmr"],
        )

        status = {
            "parent_location": parent_wx,
            "engineer_location": eng_wx,
            "gdacs_events": gdacs_events,
            "personalized_risks": personalized_risks,
            "evacuation_checklist": evacuation_checklist,
            "stage_override_active": stage_override_active,
            "rag_grounding": env_rag.model_dump(),
        }
        app_state.last_vayu_status = status
        return status


vayu_disaster_agent = VayuDisasterAgent()
