from __future__ import annotations

from typing import Any, Optional

from app.events import event_bus
from app.schemas import Severity
from mcp_server import MCP_TOOL_REGISTRY


def get_orchestrator_status() -> dict[str, Any]:
    """Return zero-AWS LangGraph + FastMCP orchestrator status."""
    return {
        "installed": True,
        "zero_aws": True,
        "sdk": "langgraph+fastmcp",
        "version": "2.0",
        "mcp_tools_count": len(MCP_TOOL_REGISTRY),
        "registered_mcp_tools": list(MCP_TOOL_REGISTRY.keys()),
    }


async def emit_agent_handoff(
    from_agent: str,
    to_agent: str,
    message: str,
    domino_id: Optional[str] = None,
    node_ids: Optional[list[str]] = None,
    model_tier: str = "ragforge:a2a-handoff",
) -> None:
    """Emit structured Agent-to-Agent handoff telemetry rendered in Demo & Telemetry Drawer."""
    await event_bus.publish(
        agent_name=f"{from_agent} -> {to_agent}",
        tool_used="Multi-Agent A2A Handoff",
        detail=message,
        severity=Severity.INFO,
        node_ids=node_ids or [],
        domino_id=domino_id,
        model_tier=model_tier,
        metadata={"handoff": True, "from_agent": from_agent, "to_agent": to_agent},
    )
