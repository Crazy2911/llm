from __future__ import annotations

import asyncio
import time
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.dischargeshield import discharge_shield_agent
from app.agents.kathapulse import kathapulse_agent
from app.agents.kavachscam import kavach_scam_agent
from app.agents.sarkarihaq import sarkari_haq_agent
from app.agents.vayudisaster import vayu_disaster_agent
from app.agents.visionguard import vision_guard_agent
from app.config import SAMPLE_DATA_DIR
from app.events import event_bus, new_trace_id
from app.graph.seed import app_state
from app.graph.vector_rag import crag_retrieve_and_grade
from app.orchestrator.strands_runtime import emit_agent_handoff
from app.providers.guardrails import enforce_guardrail
from app.schemas import Severity, VisionEventRequest
from mcp_server import invoke_mcp_tool


class DominoState(TypedDict, total=False):
    domino_id: str
    domino_number: int
    crag_context: dict[str, Any]
    discharge_result: dict[str, Any]
    vayu_result: dict[str, Any]
    kathapulse_result: dict[str, Any]
    scam_result: dict[str, Any]
    vision_result: dict[str, Any]
    schemes_result: list[dict[str, Any]]
    bill_result: dict[str, Any]
    summary: str


# ---------------------------------------------------------------------------
# Shared CRAG `grade_context` LangGraph Node (runs before generation)
# ---------------------------------------------------------------------------
async def _grade_context_node(state: DominoState) -> DominoState:
    domino_id = state["domino_id"]
    num = state.get("domino_number", 1)
    query_map = {
        1: "Furosemide Lasix Frusenex diuretic hypertension heatwave Vijayawada",
        2: "Krishna River Boat Ride childhood story Aarav Savitri Devi",
        3: "Savitri Devi Rahul Aarav family safety scam",
        4: "Ayushman Bharat PM-JAY 70+ senior hospitalization Savitri Devi",
    }
    crag = await crag_retrieve_and_grade(
        app_state.kg,
        query=query_map.get(num, "Savitri Devi family health"),
        agent_name="LangGraph CRAG",
        top_k_initial=10,
        top_n_final=3,
        domino_id=domino_id,
    )
    return {"crag_context": crag}


# ---------------------------------------------------------------------------
# Domino 1 — The Compound Life-Safety Chain (LangGraph + MCP + CRAG + Guardrail)
# ---------------------------------------------------------------------------
async def _d1_discharge_and_vayu(state: DominoState) -> DominoState:
    domino_id = state["domino_id"]
    pdf_path = SAMPLE_DATA_DIR / "discharge_summary_savitri.pdf"
    rx_path = SAMPLE_DATA_DIR / "prescription_strip.png"
    pdf_bytes = pdf_path.read_bytes()
    img_bytes = rx_path.read_bytes() if rx_path.exists() else None

    await emit_agent_handoff(
        "MaskVault",
        "DischargeShield",
        "Passing PII-redacted discharge summary + pill-strip context for RxNorm salt duplication check.",
        domino_id=domino_id,
        node_ids=["grandparent_savitri", "med_lasix"],
    )
    # Execute DischargeShield, VayuDisaster & standardized MCP tools concurrently
    discharge_res, vayu_res, _mcp_drug, _mcp_wx = await asyncio.gather(
        discharge_shield_agent.audit_discharge(
            pdf_bytes=pdf_bytes,
            filename="discharge_summary_savitri.pdf",
            image_bytes=img_bytes,
            domino_id=domino_id,
        ),
        vayu_disaster_agent.check_hazards(
            demo_heat_override=True,
            domino_id=domino_id,
        ),
        invoke_mcp_tool(
            "check_drug_interaction",
            domino_id=domino_id,
            drug_a="Furosemide",
            drug_b="Furosemide",
        ),
        invoke_mcp_tool(
            "get_weather_hazard",
            domino_id=domino_id,
        ),
    )
    return {
        "discharge_result": discharge_res.model_dump(),
        "vayu_result": vayu_res,
    }


async def _d1_kathapulse_call(state: DominoState) -> DominoState:
    domino_id = state["domino_id"]
    await emit_agent_handoff(
        "DischargeShield + VayuDisaster",
        "KathaPulse",
        "Handing off duplicate Furosemide warning + 41.2°C dehydration risk to synthesize calm vernacular call for Amma.",
        domino_id=domino_id,
        node_ids=["grandparent_savitri", "env_vijayawada", "med_lasix"],
    )
    warnings = [
        "Please do NOT take Frusenex 40mg tonight because you already take Lasix 40mg — both are Furosemide.",
        "Vijayawada heat is 41.2°C today, so please stay indoors and sip electrolyte water slowly.",
    ]
    sched = state.get("discharge_result", {}).get("vernacular_schedule", {}).get("en-IN", [])
    reminders = [{"time": s["slot"], "label": s["instruction"]} for s in sched]
    kp_res = await kathapulse_agent.initiate_voice_checkin(
        language="en-IN",
        warnings=warnings,
        reminders=reminders,
        domino_id=domino_id,
    )
    return {
        "kathapulse_result": kp_res,
        "summary": "Domino 1 complete: MaskVault redacted PII -> DischargeShield caught duplicate Furosemide -> VayuDisaster flagged 41.2°C dehydration risk -> KathaPulse initiated Amma's vernacular warning call.",
    }


def _build_domino1_graph():
    sg = StateGraph(DominoState)
    sg.add_node("grade_context", _grade_context_node)
    sg.add_node("discharge_and_vayu", _d1_discharge_and_vayu)
    sg.add_node("kathapulse_call", _d1_kathapulse_call)
    sg.add_edge(START, "grade_context")
    sg.add_edge("grade_context", "discharge_and_vayu")
    sg.add_edge("discharge_and_vayu", "kathapulse_call")
    sg.add_edge("kathapulse_call", END)
    return sg.compile()


# ---------------------------------------------------------------------------
# Domino 2 — The Silent Cognitive Cliff (LangGraph + CRAG + MCP)
# ---------------------------------------------------------------------------
async def _d2_cognitive_cliff(state: DominoState) -> DominoState:
    domino_id = state["domino_id"]
    await invoke_mcp_tool(
        "query_family_graph",
        domino_id=domino_id,
        query="Krishna River Boat Ride Aarav Savitri Devi",
        top_n=3,
    )
    kp_res = await kathapulse_agent.run_month6_stage_cliff(domino_id=domino_id)
    return {
        "kathapulse_result": kp_res,
        "summary": "Domino 2 complete: Month 6 live call crossed 2.2σ acute cliff with red graph contradiction edge -> published Aarav's storybook + Non-Diagnostic Neurologist Brief.",
    }


def _build_domino2_graph():
    sg = StateGraph(DominoState)
    sg.add_node("grade_context", _grade_context_node)
    sg.add_node("cognitive_cliff", _d2_cognitive_cliff)
    sg.add_edge(START, "grade_context")
    sg.add_edge("grade_context", "cognitive_cliff")
    sg.add_edge("cognitive_cliff", END)
    return sg.compile()


# ---------------------------------------------------------------------------
# Domino 3 — Deepfake Scam Intercept (LangGraph + Guardrail)
# ---------------------------------------------------------------------------
async def _d3_scam_intercept(state: DominoState) -> DominoState:
    domino_id = state["domino_id"]
    res = await kavach_scam_agent.analyze_call(use_sample=True, domino_id=domino_id)
    await enforce_guardrail(
        f"KavachScam blocked synthetic Digital Arrest scam ({res.combined_risk:.1f}% risk) and alerted Rahul.",
        agent_name="KavachScam",
        context_snippets=[res.transcript, "Digital Arrest", "Rahul", "KavachScam"],
        domino_id=domino_id,
        model_tier="fast:nova-lite",
    )
    return {
        "scam_result": res.model_dump(),
        "summary": f"Domino 3 complete: KavachScam blocked synthetic 'Digital Arrest' call ({res.combined_risk:.1f}% risk) and alerted Rahul.",
    }


def _build_domino3_graph():
    sg = StateGraph(DominoState)
    sg.add_node("grade_context", _grade_context_node)
    sg.add_node("scam_intercept", _d3_scam_intercept)
    sg.add_edge(START, "grade_context")
    sg.add_edge("grade_context", "scam_intercept")
    sg.add_edge("scam_intercept", END)
    return sg.compile()


# ---------------------------------------------------------------------------
# Domino 4 — Webcam Fall + Autonomous Escalation + Schemes & BillAudit
# ---------------------------------------------------------------------------
async def _d4_fall_and_welfare(state: DominoState) -> DominoState:
    domino_id = state["domino_id"]
    req = VisionEventRequest(
        mode="fall_watch",
        event_type="possible_fall",
        torso_angle_deg=81.4,
        bbox_aspect_ratio=1.68,
        hip_velocity=2.45,
        stillness_sec=4.2,
        simulated=True,
    )
    vis_state = await vision_guard_agent.handle_pose_event(
        req, auto_escalate_after_sec=2, domino_id=domino_id
    )
    await asyncio.sleep(2.3)
    return {"vision_result": dict(vis_state)}


async def _d4_schemes_and_bill(state: DominoState) -> DominoState:
    domino_id = state["domino_id"]
    bill_path = SAMPLE_DATA_DIR / "hospital_bill_sample.pdf"
    schemes, bill, _mcp_schemes = await asyncio.gather(
        sarkari_haq_agent.match_schemes(query="Ayushman Bharat 70+ senior hospitalization", domino_id=domino_id),
        sarkari_haq_agent.audit_hospital_bill(
            pdf_bytes=bill_path.read_bytes(),
            filename="hospital_bill_sample.pdf",
            domino_id=domino_id,
        ),
        invoke_mcp_tool(
            "match_govt_schemes",
            domino_id=domino_id,
            query="Ayushman Bharat 70+ senior hospitalization",
        ),
    )
    summary = (
        f"Domino 4 complete: VisionGuard escalated unanswered fall with 1-Click Doctor Brief + SNS; "
        f"SarkariHaq matched PM-JAY 70+ cover & BillAudit flagged ₹{bill['potential_savings_inr']:,} overcharges."
    )
    await enforce_guardrail(
        summary,
        agent_name="SarkariHaq",
        context_snippets=["Ayushman Bharat PM-JAY 70+", "BillAudit", "overcharge", "Doctor Brief"],
        domino_id=domino_id,
        model_tier="fast:nova-lite",
    )
    return {
        "schemes_result": schemes,
        "bill_result": bill,
        "summary": summary,
    }


def _build_domino4_graph():
    sg = StateGraph(DominoState)
    sg.add_node("grade_context", _grade_context_node)
    sg.add_node("fall_and_welfare", _d4_fall_and_welfare)
    sg.add_node("schemes_and_bill", _d4_schemes_and_bill)
    sg.add_edge(START, "grade_context")
    sg.add_edge("grade_context", "fall_and_welfare")
    sg.add_edge("fall_and_welfare", "schemes_and_bill")
    sg.add_edge("schemes_and_bill", END)
    return sg.compile()


DOMINO_GRAPHS = {
    1: _build_domino1_graph(),
    2: _build_domino2_graph(),
    3: _build_domino3_graph(),
    4: _build_domino4_graph(),
}


async def run_domino_pipeline(domino_number: int, domino_id: str) -> dict[str, Any]:
    trace_id = new_trace_id(f"dom{domino_number}")
    t0 = time.perf_counter()
    titles = {
        1: "Domino 1 — Compound Life-Safety Chain (Discharge + Heat + Vernacular Call)",
        2: "Domino 2 — Silent Cognitive Cliff (Month 6 Z-Score + Graph Contradiction + Storybook)",
        3: "Domino 3 — Deepfake Voice & Digital Arrest Scam Intercept",
        4: "Domino 4 — Fall Escalation + Doctor Brief + PM-JAY 70+ & BillAudit",
    }
    await event_bus.publish(
        agent_name="LangGraph Orchestrator",
        tool_used="LangGraph StateGraph + CRAG + MCP",
        detail=f"Launching {titles.get(domino_number, f'Domino {domino_number}')}...",
        severity=Severity.INFO,
        status="running",
        node_ids=["grandparent_savitri", "caregiver_rahul"],
        domino_id=domino_id,
        trace_id=trace_id,
        model_tier="router:2-tier",
    )
    graph = DOMINO_GRAPHS[domino_number]
    final_state = await graph.ainvoke(
        {"domino_id": domino_id, "domino_number": domino_number}
    )
    total_ms = (time.perf_counter() - t0) * 1000.0
    await event_bus.publish(
        agent_name="LangGraph Orchestrator",
        tool_used="LangGraph StateGraph",
        detail=final_state.get("summary", f"Domino {domino_number} completed."),
        severity=Severity.GREEN,
        status="completed",
        domino_id=domino_id,
        trace_id=trace_id,
        latency_ms=total_ms,
        model_tier="router:2-tier",
    )
    return dict(final_state)
