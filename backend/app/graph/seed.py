from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.clients.schemes_loader import load_scheme_documents
from app.cognitive.baseline import (
    classify_cognitive_triage,
    compute_personal_baseline,
    detect_graph_anomalies,
    score_against_baseline,
)
from app.cognitive.metrics import compute_speech_metrics, synthesize_word_timestamps
from app.config import settings
from app.graph.knowledge_graph import FamilyKnowledgeGraph
from app.providers.local.watercolor_themes import WatercolorStorybookProvider
from app.providers.local.io_providers import LocalBlobProvider
from app.schemas import (
    AlertItem,
    AmmaPhoneState,
    CognitiveAssessment,
    Storybook,
    StorybookPanel,
    TriageState,
)
from sample_data.generate_samples import ensure_sample_files


SEED_STORIES: list[dict[str, Any]] = [
    # Months 1–3: Fluent personal baseline (~pause_ratio 0.08-0.13, MATTR ~0.75-0.82, Z ~0.0)
    {
        "session_id": "sess_m1_01",
        "month": 1,
        "date": "2026-07-12T19:30:00+05:30",
        "title": "Monsoon Mango Pickle",
        "language": "en-IN",
        "transcript": (
            "During July monsoon clouds in Kanuru, my mother spread green mangoes across the wide stone courtyard. "
            "Every afternoon we mixed roasted mustard powder, bright crimson chili, sesame oil, and sea salt inside tall ceramic jars. "
            "When rain drummed against the veranda tiles, sweet spice fragrance floated toward the banyan tree where playful sparrows gathered. "
            "Little Aarav would love tasting crisp mango slices straight from grandmother's wooden spoon."
        ),
        "timing": {"base_gap_sec": 0.06, "pre_noun_pause_sec": 0.10, "long_pause_prob": 0.04, "long_pause_sec": 0.55, "seed": 101},
        "entities": ["mem_mango_pickle", "mem_kanuru_courtyard", "child_aarav"],
        "storybook": True,
    },
    {
        "session_id": "sess_m1_02",
        "month": 1,
        "date": "2026-07-26T19:35:00+05:30",
        "title": "Morning Jasmine Garland",
        "language": "en-IN",
        "transcript": (
            "Before sunrise at Vijayawada temple bazaar, flower sellers wove cool white jasmine buds with soft banana fiber threads. "
            "My father walked briskly past brass bell shops carrying copper tumblers of filter coffee and fresh jaggery laddus. "
            "Temple bells echoed gently across quiet lanes while cool breeze brushed neem leaves along the garden fence. "
            "Aarav always smiles when he smells jasmine flowers on Sunday mornings."
        ),
        "timing": {"base_gap_sec": 0.06, "pre_noun_pause_sec": 0.11, "long_pause_prob": 0.04, "long_pause_sec": 0.52, "seed": 102},
        "entities": ["mem_temple_bells", "child_aarav"],
        "storybook": False,
    },
    {
        "session_id": "sess_m2_01",
        "month": 2,
        "date": "2026-08-14T19:20:00+05:30",
        "title": "Krishna River Boat Ride",
        "language": "en-IN",
        "transcript": (
            "On August festival evenings near Prakasham Barrage, fishermen steered wooden ferries across shimmering silver Krishna river water. "
            "Golden lantern reflections danced beside lotus blossoms while warm breeze carried folk songs toward distant stone steps. "
            "My younger brother held paper boats carefully so gentle river waves carried tiny cotton wicks downstream toward the glowing bridge. "
            "Tell Aarav we will watch boats sail across Krishna river during winter holidays."
        ),
        "timing": {"base_gap_sec": 0.07, "pre_noun_pause_sec": 0.11, "long_pause_prob": 0.05, "long_pause_sec": 0.54, "seed": 201},
        "entities": ["mem_krishna_river", "child_aarav"],
        "storybook": True,
    },
    {
        "session_id": "sess_m2_02",
        "month": 2,
        "date": "2026-08-29T19:25:00+05:30",
        "title": "Slate & Chalk School Rain",
        "language": "en-IN",
        "transcript": (
            "Walking home from Kanuru primary school under wide black umbrellas, children raced paper sailboats through puddle streams. "
            "Teachers wrote Telugu poems neatly using white chalk on smooth slate boards while thunder rumbled above tall coconut palms. "
            "At home grandmother served steaming rice mixed with roasted pepper ghee and warm tamarind rasam inside shiny steel plates. "
            "Aarav writes neatly in Grade Two just like Rahul did back then."
        ),
        "timing": {"base_gap_sec": 0.07, "pre_noun_pause_sec": 0.12, "long_pause_prob": 0.05, "long_pause_sec": 0.55, "seed": 202},
        "entities": ["mem_kanuru_courtyard", "child_aarav", "caregiver_rahul"],
        "storybook": False,
    },
    {
        "session_id": "sess_m3_01",
        "month": 3,
        "date": "2026-09-18T19:30:00+05:30",
        "title": "Diwali Clay Lamps",
        "language": "en-IN",
        "transcript": (
            "Every October evening before Diwali twilight, our family soaked terracotta clay diyas inside cool brass buckets along the terrace parapet. "
            "We rolled fresh cotton wicks, poured warm sesame oil, and lit rows of golden lamps glowing against deep velvet indigo sky. "
            "Cousins shared crisp sesame laddus and admired sparkling rangoli patterns drawn with bright rice flour near the courtyard gate. "
            "Aarav loves lighting golden clay lamps beside grandmother every festival night."
        ),
        "timing": {"base_gap_sec": 0.06, "pre_noun_pause_sec": 0.12, "long_pause_prob": 0.05, "long_pause_sec": 0.58, "seed": 301},
        "entities": ["mem_diwali_lamps", "child_aarav"],
        "storybook": True,
    },
    {
        "session_id": "sess_m3_02",
        "month": 3,
        "date": "2026-09-29T19:15:00+05:30",
        "title": "Evening Radio Cricket",
        "language": "en-IN",
        "transcript": (
            "Neighbors gathered around our wooden transistor radio on breezy courtyard benches listening eagerly to lively cricket commentary. "
            "Uncle brewed cardamom tea inside brass kettles while bicycles rang bells along bustling Kanuru market streets below. "
            "Stars shimmered softly above mango branches once cool evening breeze settled across the quiet terrace."
        ),
        "timing": {"base_gap_sec": 0.07, "pre_noun_pause_sec": 0.11, "long_pause_prob": 0.04, "long_pause_sec": 0.56, "seed": 302},
        "entities": ["mem_kanuru_courtyard"],
        "storybook": False,
    },
    # Month 4: Subtle early drift (pause_ratio ~0.16-0.19, slightly higher pronoun substitution & pre-noun latency)
    {
        "session_id": "sess_m4_01",
        "month": 4,
        "date": "2026-10-16T19:40:00+05:30",
        "title": "Train to Uncle's Orchard",
        "language": "en-IN",
        "transcript": (
            "We took that morning train from the station, um, it went past those green fields near the river. "
            "My father bought those sweet things in a basket and handed them to us by the window. "
            "There were tall trees there, and it was very warm, um, we sat near that bridge listening to them sing. "
            "Tell Aarav about that train ride when he finishes school."
        ),
        "timing": {"base_gap_sec": 0.10, "pre_noun_pause_sec": 0.28, "long_pause_prob": 0.10, "long_pause_sec": 0.72, "seed": 401},
        "entities": ["mem_krishna_river", "child_aarav"],
        "storybook": False,
    },
    {
        "session_id": "sess_m4_02",
        "month": 4,
        "date": "2026-10-30T19:45:00+05:30",
        "title": "Lanterns in the Courtyard",
        "language": "en-IN",
        "transcript": (
            "Before the festival night, we put those little clay things out on the wall, um, yes those ones with oil. "
            "They glowed nicely in the dark and everyone came over there with sweets. "
            "I kept looking for that brass thing we used for the wicks, um, it was somewhere in the kitchen."
        ),
        "timing": {"base_gap_sec": 0.11, "pre_noun_pause_sec": 0.30, "long_pause_prob": 0.12, "long_pause_sec": 0.76, "seed": 402},
        "entities": ["mem_diwali_lamps"],
        "storybook": False,
    },
    # Month 5: Mild-to-moderate drift (Z ~1.1–1.5, AMBER range) + recent story told 24h ago so Month 6 triggers 48h repeat!
    {
        "session_id": "sess_m5_01",
        "month": 5,
        "date": "2026-11-22T19:30:00+05:30",
        "title": "Market Baskets in Rain",
        "language": "en-IN",
        "transcript": (
            "Um, we went down to that market thing when the rain came down hard, yes it came down hard. "
            "She carried that basket thing with those yellow fruits inside it, um, wait what were they called. "
            "They smelled sweet and we walked back there, back there near the big tree."
        ),
        "timing": {"base_gap_sec": 0.13, "pre_noun_pause_sec": 0.36, "long_pause_prob": 0.15, "long_pause_sec": 0.85, "seed": 501},
        "entities": ["mem_mango_pickle"],
        "storybook": False,
    },
    {
        "session_id": "sess_m5_02",
        "month": 5,
        "date": "2026-12-10T19:30:00+05:30",
        "title": "Krishna River Boat Memory",
        "language": "en-IN",
        "transcript": (
            "Um, we went down to the Krishna river in that wooden boat, yes that wooden boat with the yellow lamp. "
            "The water was shining near the bridge and we floated that little paper thing on the water. "
            "Tell him about the wooden boat on the Krishna river, um, it was such a bright evening."
        ),
        "timing": {"base_gap_sec": 0.14, "pre_noun_pause_sec": 0.40, "long_pause_prob": 0.16, "long_pause_sec": 0.88, "seed": 502},
        "entities": ["mem_krishna_river"],
        "storybook": False,
    },
]

# Prepared Month 6 Live Stage Recording (triggers >2.2σ Acute Cliff + 48h Verbatim Repeat + Entity Contradiction!)
MONTH6_STAGE_STORY: dict[str, Any] = {
    "session_id": "sess_m6_live",
    "month": 6,
    "date": "2026-12-11T21:15:00+05:30",
    "title": "Krishna River Boat (Evening Call)",
    "language": "en-IN",
    "transcript": (
        "Um... wait, we went down to the Krishna river in that wooden boat, yes that wooden boat with the yellow lamp. "
        "Uh, that thing on the water, it was shining near the bridge, near the bridge, and we floated that little paper thing on it. "
        "Um... tell my grandson little Ravi, yes tell little Ravi about the wooden boat on the Krishna river from our house in Bengaluru. "
        "Wait... it was that thing, that wooden boat, um, yes that wooden boat."
    ),
    "timing": {
        "base_gap_sec": 0.22,
        "pre_noun_pause_sec": 0.68,
        "long_pause_prob": 0.28,
        "long_pause_sec": 1.18,
        "seed": 601,
    },
}


@dataclass
class AppRuntimeState:
    kg: FamilyKnowledgeGraph = field(default_factory=FamilyKnowledgeGraph)
    assessments: list[CognitiveAssessment] = field(default_factory=list)
    baseline: dict[str, dict[str, float]] = field(default_factory=dict)
    storybooks: list[Storybook] = field(default_factory=list)
    alerts: list[AlertItem] = field(default_factory=list)
    triage: TriageState = field(default_factory=TriageState)
    amma_phone: AmmaPhoneState = field(default_factory=AmmaPhoneState)
    caregiver_feed: list[dict[str, Any]] = field(default_factory=list)
    last_discharge_audit: dict[str, Any] | None = None
    last_scam_result: dict[str, Any] | None = None
    last_vayu_status: dict[str, Any] | None = None
    last_bill_audit: dict[str, Any] | None = None
    last_kitchen_plan: dict[str, Any] | None = None
    last_vision_state: dict[str, Any] = field(
        default_factory=lambda: {
            "mode": "fall_watch",
            "status": "monitoring",
            "rep_count": 0,
            "last_event": None,
            "emergency_brief_url": None,
        }
    )
    aws_cost_estimate_usd: float = 0.0
    schemes: list[dict[str, Any]] = field(default_factory=list)


app_state = AppRuntimeState()


async def seed_initial_state() -> None:
    """Idempotently seed the complete 5-month family dataset, graph, storybooks, and sample PDFs."""
    ensure_sample_files()

    kg = app_state.kg
    kg.clear()
    app_state.assessments.clear()
    app_state.storybooks.clear()
    app_state.alerts.clear()
    app_state.last_discharge_audit = None
    app_state.last_scam_result = None
    app_state.last_vayu_status = None
    app_state.last_bill_audit = None
    app_state.last_kitchen_plan = None
    app_state.last_vision_state = {
        "mode": "fall_watch",
        "status": "monitoring",
        "rep_count": 0,
        "last_event": None,
        "emergency_brief_url": None,
    }

    # 1. Family & Caregiver Nodes
    kg.upsert_node(
        "grandparent_savitri",
        "Grandparent",
        "Savitri Devi (72)",
        name="Savitri Devi",
        age=72,
        city=settings.parent_city,
        lat=settings.parent_lat,
        lon=settings.parent_lon,
        languages=["en-IN", "te-IN", "hi-IN"],
        labs={"creatinine_mg_dl": 1.18, "egfr": 52, "bp": "148/88", "hba1c": 7.1, "potassium": 3.6},
        diet_restrictions=["Type 2 Diabetes (Low-GI)", "Low-Sodium (Hypertension)", "Hydration-Sensitive"],
    )
    kg.upsert_node(
        "child_aarav",
        "Child",
        "Aarav (7, Grade 2)",
        name="Aarav",
        age=7,
        grade="Grade 2",
        bedtime="20:30",
        allergies=["Peanut Allergy (Mild-Moderate)"],
        city=settings.engineer_city,
    )
    kg.upsert_node(
        "caregiver_rahul",
        "Caregiver",
        "Rahul (34, Engineer)",
        name="Rahul Sharma",
        role="Working Engineer (Primary Buyer)",
        age=34,
        city=settings.engineer_city,
        lat=settings.engineer_lat,
        lon=settings.engineer_lon,
        focus_mode=True,
        status="Production On-Call / Focus Mode",
    )
    kg.upsert_node(
        "caregiver_lakshmi",
        "Caregiver",
        "Lakshmi (Home Attendant)",
        name="Lakshmi",
        role="Home Attendant (Kanuru)",
        phone="+91 98480 44110",
    )
    kg.upsert_node(
        "caregiver_ramesh",
        "Caregiver",
        "Ramesh Uncle (Neighbor)",
        name="Ramesh Uncle",
        role="Pre-Authorized Emergency Neighbor (4 mins away)",
        phone=settings.alert_neighbor_phone,
    )
    kg.upsert_node(
        "caregiver_dr_rao",
        "Caregiver",
        "Dr. Srinivas Rao (Cardiologist)",
        name="Dr. Srinivas Rao",
        role="Cardiologist — Vijayawada Heart Hospital",
    )

    kg.add_edge("caregiver_rahul", "grandparent_savitri", "CARES_FOR")
    kg.add_edge("caregiver_rahul", "child_aarav", "CARES_FOR")
    kg.add_edge("caregiver_lakshmi", "grandparent_savitri", "CARES_FOR")
    kg.add_edge("caregiver_ramesh", "grandparent_savitri", "CARES_FOR")
    kg.add_edge("caregiver_dr_rao", "grandparent_savitri", "CARES_FOR")
    kg.add_edge("child_aarav", "grandparent_savitri", "GRANDCHILD_OF")

    # 2. Conditions
    conditions = [
        ("cond_hypertension", "Hypertension", "Chronic Stage 1-2; monitored daily"),
        ("cond_asthma", "Mild Asthma", "Sensitive to PM2.5 > 150 / winter smog"),
        ("cond_t2dm", "Type 2 Diabetes", "HbA1c 7.1%; low-GI diet required"),
    ]
    for cid, label, desc in conditions:
        kg.upsert_node(cid, "Condition", label, description=desc)
        kg.add_edge("grandparent_savitri", cid, "HAS_CONDITION")

    kg.upsert_node(
        "cond_peanut_allergy",
        "Condition",
        "Peanut Allergy",
        description="Strictly avoid peanuts and peanut oils in all child meals",
    )
    kg.add_edge("child_aarav", "cond_peanut_allergy", "HAS_CONDITION")

    # 3. Existing Home Medications (Lasix 40mg = Furosemide will collide with Discharge Frusenex 40mg!)
    home_meds = [
        ("med_lasix", "Lasix 40mg", "Furosemide", "40mg", "Once daily", "Morning", "Loop Diuretic"),
        ("med_glycomet", "Glycomet 500mg", "Metformin", "500mg", "Twice daily", "After meals", "Biguanide"),
        ("med_telma", "Telma 40mg", "Telmisartan", "40mg", "Once daily", "Morning", "ARB Antihypertensive"),
    ]
    for mid, brand, salt, dose, freq, timing, dclass in home_meds:
        kg.upsert_node(
            mid,
            "Medication",
            f"{brand} ({salt})",
            brand_name=brand,
            generic_salt=salt,
            dosage_mg=dose,
            frequency=freq,
            timing=timing,
            drug_class=dclass,
            source="home",
        )
        kg.add_edge("grandparent_savitri", mid, "TAKES", source_type="home")

    # 4. Core Memory Entities
    memories = [
        ("mem_mango_pickle", "Monsoon Mango Pickle", "Kanuru courtyard tradition"),
        ("mem_krishna_river", "Krishna River Boat Ride", "Vijayawada Prakasham Barrage ferries"),
        ("mem_diwali_lamps", "Diwali Clay Lamps", "Terrace terracotta diyas"),
        ("mem_kanuru_courtyard", "Kanuru Courtyard", "Savitri Devi's childhood home"),
        ("mem_temple_bells", "Vijayawada Temple Bells", "Sunday jasmine garland walks"),
    ]
    for nid, label, desc in memories:
        kg.upsert_node(nid, "MemoryEntity", label, description=desc)

    # 5. Environment Node
    kg.upsert_node(
        "env_vijayawada",
        "Environment",
        "Vijayawada Climate & AQI",
        city=settings.parent_city,
        lat=settings.parent_lat,
        lon=settings.parent_lon,
        temperature_c=31.4,
        pm2_5=68.4,
        us_aqi=156,
    )
    kg.add_edge("grandparent_savitri", "env_vijayawada", "EXPOSED_TO")

    # 6. Government Schemes
    schemes = load_scheme_documents()
    app_state.schemes = schemes
    for s in schemes:
        kg.upsert_node(
            s["id"],
            "Scheme",
            s["title"][:34],
            full_title=s["title"],
            benefit=s["benefit"],
            eligibility=s["eligibility_rule"],
            official_url=s["official_url"],
            target_group=s["target_group"],
        )
        if s["target_group"] == "Grandparent":
            kg.add_edge("grandparent_savitri", s["id"], "ELIGIBLE_FOR")
        elif s["target_group"] == "Child":
            kg.add_edge("child_aarav", s["id"], "ELIGIBLE_FOR")
        else:
            kg.add_edge("caregiver_rahul", s["id"], "ELIGIBLE_FOR")

    # 7. Compute Genuine 5-Month Longitudinal Speech Metrics & Baseline
    computed_raw: list[tuple[dict[str, Any], Any]] = []
    for item in SEED_STORIES:
        words = synthesize_word_timestamps(item["transcript"], **item["timing"])
        metrics = compute_speech_metrics(words)
        computed_raw.append((item, metrics))

    # Baseline strictly from Months 1–3
    baseline_metrics = [m for item, m in computed_raw if item["month"] <= 3]
    baseline = compute_personal_baseline(baseline_metrics)
    app_state.baseline = baseline

    art_gen = WatercolorStorybookProvider()
    blob = LocalBlobProvider()
    prior_dicts: list[dict[str, Any]] = []

    for item, metrics in computed_raw:
        z_scores, z_comp, acute_cliff = score_against_baseline(metrics, baseline)
        contradictions, repeats = detect_graph_anomalies(
            item["transcript"], item["date"], prior_dicts, kg
        )
        triage = classify_cognitive_triage(z_comp, acute_cliff, contradictions, repeats)
        assessment = CognitiveAssessment(
            session_id=item["session_id"],
            month=item["month"],
            date=item["date"],
            title=item["title"],
            language=item["language"],
            transcript=item["transcript"],
            metrics=metrics,
            z_scores=z_scores,
            z_composite=z_comp,
            acute_cliff_triggered=acute_cliff,
            contradictions=contradictions,
            verbatim_repeats=repeats,
            triage=triage,
        )
        app_state.assessments.append(assessment)
        prior_dicts.append(
            {
                "session_id": item["session_id"],
                "title": item["title"],
                "date": item["date"],
                "transcript": item["transcript"],
            }
        )

        # Add Story / SpeechSession node for key stories
        if item.get("storybook"):
            story_id = f"story_{item['session_id']}"
            kg.upsert_node(
                story_id,
                "Story",
                item["title"],
                month=item["month"],
                date=item["date"],
                z_composite=z_comp,
            )
            kg.add_edge("grandparent_savitri", story_id, "TOLD_STORY")
            for ent in item.get("entities", []):
                if kg.get_node(ent):
                    kg.add_edge(story_id, ent, "MENTIONS")

            # Generate 3 illustrated watercolor panels for Aarav's Bedtime Storybook shelf
            sentences = [s.strip() for s in item["transcript"].split(".") if s.strip()]
            panels: list[StorybookPanel] = []
            for idx in range(3):
                cap = sentences[idx] if idx < len(sentences) else item["title"]
                panel_bytes, ext = await art_gen.generate_panel(
                    title=item["title"],
                    caption=cap,
                    scene_prompt=item["transcript"],
                    panel_index=idx + 1,
                )
                ctype = "image/png" if ext == "png" else "image/jpeg"
                url = await blob.save_blob(
                    f"storybooks/{item['session_id']}_panel_{idx + 1}.{ext}",
                    panel_bytes,
                    ctype,
                )
                panels.append(
                    StorybookPanel(
                        panel_index=idx + 1,
                        caption=cap,
                        image_url=url,
                        prompt=f"Warm storybook illustration: {cap}",
                    )
                )
            app_state.storybooks.append(
                Storybook(
                    id=f"book_{item['session_id']}",
                    story_session_id=item["session_id"],
                    title=item["title"],
                    date=item["date"][:10],
                    language=item["language"],
                    narration_text=item["transcript"],
                    audio_url=None,
                    panels=panels,
                )
            )

    # Pre-generate 1 local cached .mp4 bedtime movie on first boot (FFmpeg Ken Burns — $0 AWS cost!)
    if app_state.storybooks:
        try:
            from app.media.movie_builder import build_storybook_movie

            first_book = app_state.storybooks[0]
            mv = await build_storybook_movie(
                story_id=first_book.story_session_id,
                title=first_book.title,
                captions=[p.caption for p in first_book.panels],
                mode="hybrid",
                target_duration_sec=6.5,
            )
            first_book.movie_url = mv["movie_url"]
            first_book.movie_mode = mv["mode"]
            first_book.movie_duration_sec = mv["duration_sec"]
        except Exception:
            pass

    # 8. Initial Caregiver Check-In Feed & Amma Phone State
    app_state.caregiver_feed = [
        {
            "id": "chk_01",
            "time": "08:15 AM",
            "actor": "Lakshmi (Home Attendant)",
            "channel": "WhatsApp Voice Check-In",
            "message": "Morning Lasix 40mg + Telma 40mg given with breakfast. Savitri Amma BP 138/84.",
            "status": "VERIFIED",
            "severity": "GREEN",
        },
        {
            "id": "chk_02",
            "time": "01:10 PM",
            "actor": "Lakshmi (Home Attendant)",
            "channel": "WhatsApp Check-In",
            "message": "Low-sodium lunch served; Amma resting indoors with fan on.",
            "status": "VERIFIED",
            "severity": "GREEN",
        },
        {
            "id": "chk_03",
            "time": "03:42 PM",
            "actor": "School Van #4 (Aarav)",
            "channel": "CareOps Autonomous Audit",
            "message": "Van delayed 18 min near Outer Ring Road. CareOps auto-notified authorized backup contact — Rahul's Focus Mode undisturbed.",
            "status": "AUTONOMOUSLY_HANDLED",
            "severity": "AMBER",
        },
    ]

    app_state.amma_phone = AmmaPhoneState(
        ringing=False,
        active_call=False,
        language="en-IN",
        caller_label="KathaPulse Daily Companion",
        current_prompt="Namaste Amma! Tap the green button whenever you're ready to record tonight's bedtime story for Aarav.",
        subtitles={
            "en-IN": "Namaste Amma! Tap the green button to share tonight's bedtime story for Aarav.",
            "hi-IN": "नमस्ते अम्मा! आरव की कहानी सुनाने के लिए हरा बटन दबाएँ।",
            "te-IN": "నమస్కారం అమ్మా! ఆరవ్ కోసం ఈరోజు కథ చెప్పడానికి ఆకుపచ్చ బటన్ నొక్కండి.",
        },
        reminders=[
            {"time": "08:00 AM", "label": "Telma 40mg + Glycomet 500mg (After breakfast)"},
            {"time": "01:30 PM", "label": "Drink 1 glass electrolyte water"},
            {"time": "08:00 PM", "label": "Glycomet 500mg (After dinner)"},
        ],
    )

    app_state.triage = TriageState(
        level="GREEN",
        compound_risk_score=0.14,
        focus_mode=True,
        engineer_status="Production On-Call / Focus Mode",
        active_signals=[
            {
                "agent": "CareOps",
                "signal": "School van 18m delay handled via backup contact",
                "risk": 0.14,
                "severity": "AMBER",
            }
        ],
        headline="All life-safety rails GREEN. 1 routine AMBER item handled autonomously without interrupting Focus Mode.",
        suppressed_amber_count=1,
        active_red_count=0,
    )

    kg.save_local()
