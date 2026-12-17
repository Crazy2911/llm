from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Optional

from db.sqlite_store import sqlite_store
from rag.engine import rag_engine
from rag.ingestion import ingest_document_zero_pii
from rag.sanitizer import humanize_slug


DEMO_MEMORY_PROFILE_TEXT = """[Family Memory Profile — Savitri Devi Sharma]
Section: Family Relationships & Daily Anchors
- Son: Rahul Sharma (34), Software Engineer living in Bengaluru. He is completely safe and calls Amma every evening at 7:30 PM.
- Grandson: Aarav (7, Grade 2), loves Amma's bedtime stories about monsoon mango pickle and the Krishna River boat ride.
- Home Address & Landmark: Kanuru, Vijayawada (near Sri Rama Temple and the mango courtyard veranda).
- Trusted Daily Helpers: Lakshmi (Home Attendant who brings morning tea at 8:00 AM and checks medicines) and Ramesh Uncle (friendly next-door neighbor).
- Daily Routine: 8:00 AM morning medicines & filter coffee; 1:00 PM lunch & short rest; 5:00 PM evening tea on the veranda; 7:30 PM video/voice call with Rahul & Aarav; 8:30 PM Aarav's bedtime story.
"""

DEMO_PHOTO_CARDS = [
    {
        "id": "card_who_rahul",
        "category": "Who",
        "title": "Rahul (Your Son)",
        "subtitle": "Safe in Bengaluru · Calls every evening at 7:30 PM",
        "question": "Who is Rahul and when is he calling me?",
        "emoji": "👨‍💻",
    },
    {
        "id": "card_who_aarav",
        "category": "Who",
        "title": "Aarav (Your Grandson, 7)",
        "subtitle": "Loves your Krishna River & mango stories",
        "question": "Who is Aarav and what story does he like?",
        "emoji": "👦",
    },
    {
        "id": "card_where_home",
        "category": "Where",
        "title": "You Are Safe at Home",
        "subtitle": "Kanuru, Vijayawada · Near Sri Rama Temple",
        "question": "Where am I right now and who is nearby?",
        "emoji": "🏡",
    },
    {
        "id": "card_what_next",
        "category": "What Next",
        "title": "Today's Gentle Routine",
        "subtitle": "Evening tea at 5:00 PM · Call with Rahul at 7:30 PM",
        "question": "What happens next in my daily routine today?",
        "emoji": "☕",
    },
]


class SmritiGuardAgent:
    """
    Module 17: SmritiGuard — Dementia & Memory Care RAG:
      - Indexes family bios, routines, home landmarks & life memories in Qdrant (`corpus_type="memory_vault"`)
      - Answers "Who / Where / What Next?" gently in TE/HI/EN citing [Family Memory Profile]
      - Logs repeated-question clusters & evening sundowning notes in SQLite `cognitive_logs`
      - Surfaces cited caregiver de-escalation steps ([Dementia Care Guide, §X]) on /parent/
      - Links "Memory Impairment — Safe-Return QR" banner onto the Golden Hour ICE Card
    """

    def __init__(self) -> None:
        self._demo_indexed = False

    async def ensure_demo_memory_vault_indexed(self) -> None:
        if self._demo_indexed:
            return
        self._demo_indexed = True
        await ingest_document_zero_pii(
            raw_text=DEMO_MEMORY_PROFILE_TEXT,
            filename="Family Memory Profile",
            family_id="demo_kanuru_family",
            member_id="grandparent_savitri",
            corpus_type="memory_vault",
        )

    async def save_family_memory_profile(
        self,
        *,
        family_id: str,
        member_id: str,
        profile_text: str,
    ) -> dict[str, Any]:
        ing = await ingest_document_zero_pii(
            raw_text=profile_text,
            filename="Family Memory Profile",
            family_id=family_id,
            member_id=member_id,
            corpus_type="memory_vault",
        )
        return {
            "family_id": family_id,
            "chunks_indexed": ing["chunks_indexed"],
            "pii_scrubbed": ing["pii_scrubbed"],
        }

    def get_photo_cards(self, *, family_id: str, is_demo: bool, members: list[dict[str, Any]], caregivers: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if is_demo:
            return DEMO_PHOTO_CARDS
        cards: list[dict[str, Any]] = []
        for m in members[:3]:
            cards.append(
                {
                    "id": f"card_{m.get('id')}",
                    "category": "Who",
                    "title": f"{m.get('name')} ({m.get('role', 'Family').title()})",
                    "subtitle": f"Lives in {m.get('city') or m.get('state') or 'Home'}",
                    "question": f"Tell me about {m.get('name')} in our family memory profile.",
                    "emoji": "💛",
                }
            )
        if caregivers:
            cards.append(
                {
                    "id": "card_helper",
                    "category": "Where",
                    "title": f"{caregivers[0].get('name')} ({caregivers[0].get('role')})",
                    "subtitle": f"Trusted helper · {caregivers[0].get('phone', '')}",
                    "question": f"Who is {caregivers[0].get('name')} and how do they help?",
                    "emoji": "🏡",
                }
            )
        return cards

    @staticmethod
    def _infer_topic(q: str) -> str:
        low = q.lower()
        if any(k in low for k in ("rahul", "son", "call", "phone", "రాహుల్", "राहुल")):
            return "family_call_time"
        if any(k in low for k in ("where", "home", "address", "landmark", "ఎక్కడ", "कहाँ")):
            return "where_am_i"
        if any(k in low for k in ("next", "routine", "tea", "dinner", "medicine", "తర్వాత", "आगे")):
            return "daily_routine"
        if any(k in low for k in ("aarav", "grandson", "story", "ఆరవ్")):
            return "grandchild_memory"
        return "memory_anchor"

    async def answer_memory_anchor(
        self,
        *,
        family_id: str,
        member_id: str,
        question: str,
        language: str = "en-IN",
        is_demo: bool = True,
        force_sundowning: bool = False,
    ) -> dict[str, Any]:
        if is_demo:
            await self.ensure_demo_memory_vault_indexed()

        rag_res = await rag_engine.query(
            question,
            family_id=family_id,
            include_public=False,  # Strictly search this family's memory_vault first!
            corpus_types=["memory_vault"],
            answer_language=language,
        )
        # If no custom memory_vault uploaded yet for a non-demo user, also allow dementia_care calm reassurance
        if rag_res.pipeline_trace.refused:
            rag_res = await rag_engine.query(
                question,
                family_id=family_id,
                include_public=True,
                corpus_types=["memory_vault", "dementia_care"],
                answer_language=language,
            )

        # Log interaction & detect repetition / evening sundowning (16:00-21:00)
        topic = self._infer_topic(question)
        hour_now = datetime.now().hour
        is_sundowning = force_sundowning or (16 <= hour_now <= 21)
        prior = sqlite_store.list_cognitive_logs(family_id, member_id)
        prior_same_topic = sum(1 for p in prior if p.get("topic_key") == topic)

        topic_label = humanize_slug(topic)
        detail_msg = (
            f"Repeated question #{prior_same_topic + 1} on {topic_label} — answered calmly citing [Family Memory Profile]."
            if prior_same_topic >= 1
            else "Answered gently citing [Family Memory Profile]."
        )
        if is_sundowning:
            detail_msg += " (Evening sundowning window noted.)"

        log_entry = sqlite_store.add_cognitive_log(
            family_id=family_id,
            member_id=member_id,
            event_type="memory_question",
            question_text=question,
            topic_key=topic,
            is_sundowning=is_sundowning,
            detail=detail_msg,
        )

        # Warm, calm, elder-facing reassurance (never leak raw [PERSON_1]/[LOCATION_1] tokens or caregiver phrasing to Amma)
        if is_demo:
            elder_answers = {
                "family_call_time": {
                    "en-IN": "You are safe, Amma. Rahul is your son in Bengaluru — he is doing well and calls you every evening at 7:30 PM.",
                    "te-IN": "మీరు సురక్షితంగా ఉన్నారు అమ్మా. రాహుల్ మీ అబ్బాయి, బెంగళూరులో క్షేమంగా ఉన్నారు. ప్రతి సాయంత్రం 7:30 గంటలకు ఫోన్ చేస్తారు.",
                    "hi-IN": "आप बिल्कुल सुरक्षित हैं अम्मा। राहुल आपका बेटा है, बेंगलुरु में ठीक है और हर शाम 7:30 बजे फोन करता है।",
                },
                "grandchild_memory": {
                    "en-IN": "Aarav is your 7-year-old grandson in Grade 2! He loves your bedtime stories about monsoon mango pickle and the Krishna River boat ride.",
                    "te-IN": "ఆరవ్ మీ 7 ఏళ్ల మనవడు అమ్మా! మీ మామిడికాయ ఆవకాయ మరియు కృష్ణా నది పడవ కథలంటే ఆరవ్‌కు చాలా ఇష్టం.",
                    "hi-IN": "आरव आपका 7 साल का पोता है अम्मा! उसे आपकी आम के अचार और कृष्णा नदी की नाव वाली कहानियाँ बहुत पसंद हैं।",
                },
                "where_am_i": {
                    "en-IN": "You are safe right at home in Kanuru, Vijayawada, near Sri Rama Temple. Lakshmi visits every morning and Ramesh Uncle lives right next door.",
                    "te-IN": "మీరు విజయవాడ కనూరులోని మీ ఇంట్లో, శ్రీరామ దేవాలయం దగ్గర సురక్షితంగా ఉన్నారు అమ్మా. లక్ష్మి రోజూ ఉదయం వస్తుంది, రమేష్ గారు పక్క ఇంట్లోనే ఉన్నారు.",
                    "hi-IN": "आप विजयवाड़ा के कनुरू में अपने घर पर, श्री राम मंदिर के पास सुरक्षित हैं अम्मा। लक्ष्मी सुबह आती है और रमेश जी पड़ोस में हैं।",
                },
                "daily_routine": {
                    "en-IN": "Everything is on track today, Amma: evening tea on the veranda at 5:00 PM, Rahul and Aarav's call at 7:30 PM, and bedtime story time at 8:30 PM.",
                    "te-IN": "అంతా సవ్యంగా ఉంది అమ్మా: సాయంత్రం 5 గంటలకు టీ, 7:30 గంటలకు రాహుల్ మరియు ఆరవ్ ఫోన్ కాల్, 8:30 గంటలకు కథ సమయం.",
                    "hi-IN": "सब कुछ समय पर है अम्मा: शाम 5 बजे चाय, 7:30 बजे राहुल और आरव का फोन, और 8:30 बजे कहानी का समय।",
                },
            }
            spoken = elder_answers.get(topic, elder_answers["where_am_i"]).get(
                language, elder_answers.get(topic, elder_answers["where_am_i"])["en-IN"]
            )
        else:
            spoken = re.sub(r"\[(?:PERSON|LOCATION|PHONE_NUMBER|MEDICAL_ID|AADHAAR_IN)_\d+\]", "your family", rag_res.answer_text)
            if "reorient" in spoken.lower() or "caregiver" in spoken.lower():
                spoken = "You are safe at home with your loved ones. Everything is taken care of, and your family is always a tap away."

        # Synthesize warm spoken audio via Edge-TTS / optional Sarvam
        from app.events import event_bus
        from app.routers.voice import _maybe_polly_tts
        from app.schemas import Severity

        audio_url = await _maybe_polly_tts(spoken, language)

        await event_bus.publish(
            agent_name="SmritiGuard",
            tool_used="SmritiGuard ➔ CareOps & KathaPulse",
            detail=(
                f"Answered memory anchor '{topic}' (repeat #{prior_same_topic + 1}, "
                f"sundowning={is_sundowning}) -> Synced caregiver de-escalation log to CareOps."
            ),
            severity=Severity.AMBER if (is_sundowning or prior_same_topic >= 1) else Severity.GREEN,
            family_id=family_id,
            target_agent="CareOps",
            model_tier="rag:smritiguard",
        )

        return {
            "question": question,
            "language": language,
            "spoken_response": spoken,
            "audio_url": audio_url,
            "citation_label": "[Family Memory Profile]",
            "repetition_count": prior_same_topic + 1,
            "is_sundowning": is_sundowning,
            "log_entry": log_entry,
            "rag_grounding": rag_res.model_dump(),
        }

    async def get_caregiver_alerts(self, *, family_id: str, member_id: Optional[str] = None) -> dict[str, Any]:
        logs = sqlite_store.list_cognitive_logs(family_id, member_id)
        topic_counts: dict[str, int] = {}
        sundowning_events = 0
        for l in logs:
            tk = l.get("topic_key") or "memory_anchor"
            topic_counts[tk] = topic_counts.get(tk, 0) + 1
            if l.get("is_sundowning"):
                sundowning_events += 1

        clusters = [
            {
                "topic": k,
                "topic_label": humanize_slug(k),
                "count": v,
                "severity": "AMBER" if v >= 2 else "GREEN",
            }
            for k, v in sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)
            if v >= 2
        ]

        rag_guide = None
        if logs or clusters:
            q = (
                "Caregiver calm non-contradictory validation and sundowning de-escalation steps for "
                f"repetitive questions ({', '.join(c['topic'] for c in clusters) or 'memory reassurance'})"
            )
            rag_res = await rag_engine.query(
                q,
                family_id=family_id,
                corpus_types=["dementia_care"],
            )
            rag_guide = rag_res.model_dump()

        return {
            "family_id": family_id,
            "total_logs": len(logs),
            "sundowning_count": sundowning_events,
            "repetition_clusters": clusters,
            "has_memory_care_flag": len(logs) >= 2 or sundowning_events >= 1,
            "recent_logs": logs[:10],
            "deescalation_guide": rag_guide,
        }


smritiguard_agent = SmritiGuardAgent()
