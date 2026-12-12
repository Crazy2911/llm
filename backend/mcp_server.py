from __future__ import annotations

import json
import time
from typing import Any

try:
    # mcp 2.x renamed FastMCP -> MCPServer
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:
    from mcp.server.fastmcp import FastMCP  # type: ignore

from app.clients.openfda import lookup_drug_label
from app.clients.open_meteo import fetch_weather_and_aqi
from app.config import DATA_DIR, settings
from app.events import event_bus
from app.graph.seed import app_state
from app.graph.vector_rag import crag_retrieve_and_grade
from app.schemas import Severity

mcp = FastMCP("KutumbOS-MCP-Server")

_INTERACTIONS = json.loads((DATA_DIR / "interactions.json").read_text(encoding="utf-8"))


@mcp.tool()
async def check_drug_interaction(drug_a: str, drug_b: str) -> dict[str, Any]:
    """Check openFDA & deterministic Indian clinical rules for salt duplication or interaction."""
    a_low, b_low = drug_a.strip().lower(), drug_b.strip().lower()
    duplicate = a_low == b_low and bool(a_low)
    matched_rules = [
        r
        for r in _INTERACTIONS.get("drug_interactions", [])
        if {s.lower() for s in r["salts"]} == {a_low, b_low}
    ]
    fda_info, source = await lookup_drug_label(drug_a)
    return {
        "drug_a": drug_a,
        "drug_b": drug_b,
        "duplicate_salt": duplicate,
        "interactions": matched_rules,
        "openfda_warning": fda_info.get("boxed_warning") or fda_info.get("warnings", ""),
        "source": source,
    }


@mcp.tool()
async def get_weather_hazard(
    lat: float = settings.parent_lat,
    lon: float = settings.parent_lon,
    city: str = settings.parent_city,
) -> dict[str, Any]:
    """Fetch live Open-Meteo temperature/PM2.5/AQI and flag heatwave + diuretic hazard."""
    wx, source = await fetch_weather_and_aqi(lat, lon, city, cache_key="parent")
    meds = app_state.kg.get_medications("grandparent_savitri")
    has_diuretic = any("furosemide" in str(m.get("generic_salt", "")).lower() for m in meds)
    return {
        "weather": wx,
        "source": source,
        "has_diuretic_in_graph": has_diuretic,
        "heat_diuretic_risk": wx.get("temperature_c", 0) >= 40.0 and has_diuretic,
    }


@mcp.tool()
async def query_family_graph(query: str, top_n: int = 3) -> dict[str, Any]:
    """Run Dense Vector GraphRAG + Cross-Encoder Rerank + CRAG context grading over the Family Graph."""
    return await crag_retrieve_and_grade(
        app_state.kg,
        query=query,
        agent_name="MCP-GraphRAG",
        top_k_initial=10,
        top_n_final=top_n,
    )


@mcp.tool()
async def match_govt_schemes(query: str = "Ayushman Bharat 70+ senior coverage") -> dict[str, Any]:
    """Retrieve and rank eligible Indian government schemes for Savitri Devi, Aarav, and Rahul."""
    crag = await crag_retrieve_and_grade(
        app_state.kg,
        query=query,
        agent_name="MCP-SarkariHaq",
        node_types=["Scheme"],
        top_k_initial=10,
        top_n_final=3,
    )
    return {
        "query": query,
        "top_score": crag["top_score"],
        "abstained": crag["abstained"],
        "schemes": [
            {
                "id": r.get("id"),
                "title": r.get("full_title", r.get("label")),
                "benefit": r.get("benefit"),
                "score": r.get("_rerank_score"),
            }
            for r in crag.get("results", [])
        ],
    }


MCP_TOOL_REGISTRY = {
    "check_drug_interaction": check_drug_interaction,
    "get_weather_hazard": get_weather_hazard,
    "query_family_graph": query_family_graph,
    "match_govt_schemes": match_govt_schemes,
}


async def invoke_mcp_tool(
    tool_name: str,
    domino_id: str | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Invoke a standardized FastMCP tool from LangGraph and emit span telemetry to SSE."""
    fn = MCP_TOOL_REGISTRY.get(tool_name)
    if fn is None:
        raise ValueError(f"Unknown MCP tool: {tool_name}")
    t0 = time.perf_counter()
    result = await fn(**kwargs)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    await event_bus.publish(
        agent_name="MCP Tool Server",
        tool_used=f"MCP:{tool_name}",
        detail=f"Executed FastMCP tool '{tool_name}' ({list(kwargs.keys())}) in {elapsed_ms:.1f}ms.",
        severity=Severity.INFO,
        domino_id=domino_id,
        latency_ms=elapsed_ms,
        model_tier="mcp-protocol",
    )
    return result


if __name__ == "__main__":
    mcp.run()
