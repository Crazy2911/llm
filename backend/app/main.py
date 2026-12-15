from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.events import event_bus
from app.graph.seed import seed_initial_state
from app.routers import agents, auth, dominoes, events, family, graph, media, rag, system, v2_modules, voice
from agents.smritiguard import smritiguard_agent
from rag.engine import rag_engine
from app.schemas import Severity


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await seed_initial_state()
    await rag_engine.ensure_bootstrapped()
    await smritiguard_agent.ensure_demo_memory_vault_indexed()
    await event_bus.publish(
        agent_name="KutumbOS Kernel",
        tool_used="Qdrant + BM25 + FlashRank + LangGraph Runtime",
        detail=(
            "KutumbOS v2 online (Zero-AWS $0/mo Free-Frontier Stack). Seeded 5-month longitudinal history & 9 RAG corpora."
        ),
        severity=Severity.GREEN,
        node_ids=["grandparent_savitri", "child_aarav", "caregiver_rahul"],
    )
    yield


app = FastAPI(
    title="KutumbOS — Multi-Agent AI Family Operating System",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"https://.*\.amplifyapp\.com",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["health"])
async def root_health():
    """ECS Express Mode / ALB health check endpoint."""
    return {"status": "ok"}


app.include_router(auth.router)
app.include_router(events.router)
app.include_router(graph.router)
app.include_router(family.router)
app.include_router(dominoes.router)
app.include_router(agents.router)
app.include_router(media.router)
app.include_router(system.router)
app.include_router(voice.router)
app.include_router(rag.router)
app.include_router(v2_modules.router)


@app.get("/.well-known/agent.json", tags=["a2a"])
async def a2a_agent_card():
    """A2A-compliant Agent Card exposing KutumbOS's 8 autonomous agent skills and handoff endpoints."""
    return {
        "protocolVersion": "0.2.6",
        "name": "KutumbOS Family Operating System",
        "description": (
            "Privacy-First 8-Agent Multi-Agent Family Operating System unifying a Living Family "
            "Knowledge Graph, Vector GraphRAG + Cross-Encoder Reranking, Corrective RAG, Guardrails, "
            "and Zero-Noise 3-Tier Triage."
        ),
        "url": "http://localhost:8001",
        "version": "2.0.0",
        "capabilities": {
            "streaming": True,
            "sse_endpoint": "/api/events",
            "mcp_server": "/backend/mcp_server.py",
            "mcp_tools": [
                "check_drug_interaction",
                "get_weather_hazard",
                "query_family_graph",
                "match_govt_schemes",
            ],
            "guardrails": {
                "non_diagnostic": True,
                "contextual_grounding": True,
                "pii_firewall_first": True,
            },
        },
        "defaultInputModes": ["application/json", "multipart/form-data", "audio/wav"],
        "defaultOutputModes": ["application/json", "text/event-stream", "application/pdf"],
        "skills": [
            {
                "id": "maskvault",
                "name": "MaskVault Privacy Firewall",
                "description": "Masks Indian PII (Aadhaar, PAN, phone, MRN) in text & OCR word-bounding-box images before external AI calls.",
                "endpoint": "/api/maskvault/redact",
            },
            {
                "id": "kathapulse",
                "name": "KathaPulse Cognitive & Storybook Companion",
                "description": "Vernacular senior check-in calls, illustrated storybooks, and deterministic non-diagnostic speech-drift Z-score/RQA screening.",
                "endpoint": "/api/kathapulse/session",
            },
            {
                "id": "dischargeshield",
                "name": "DischargeShield Medication Auditor",
                "description": "Detects silent generic salt duplications (Lasix + Frusenex -> Furosemide) and interactions via openFDA.",
                "endpoint": "/api/discharge/audit",
            },
            {
                "id": "kavachscam",
                "name": "KavachScam Voice & Fraud Shield",
                "description": "Dual-layer acoustic spoof analysis + social-engineering Digital Arrest scam blocking.",
                "endpoint": "/api/kavach/analyze",
            },
            {
                "id": "visionguard",
                "name": "VisionGuard & KidsFit Pose AI",
                "description": "In-browser MediaPipe Pose fall escalation with 10s voice check & posture rep tracking.",
                "endpoint": "/api/vision/event",
            },
            {
                "id": "vayudisaster",
                "name": "VayuDisaster Environmental Guard",
                "description": "Open-Meteo weather/AQI + UN GDACS alerts personalized against Knowledge Graph meds & conditions.",
                "endpoint": "/api/vayu/status",
            },
            {
                "id": "sarkarihaq",
                "name": "SarkariHaq & BillAudit",
                "description": "Dense Vector GraphRAG government scheme matcher (PM-JAY 70+) + live portal ingestion + hospital bill overcharge audit.",
                "endpoint": "/api/sarkari/schemes",
            },
            {
                "id": "careops",
                "name": "CareOps & Kitchen",
                "description": "Zero-noise caregiver handoff automation + dual-generation diabetic/peanut-free meal planning.",
                "endpoint": "/api/careops/checkin",
            },
        ],
    }
