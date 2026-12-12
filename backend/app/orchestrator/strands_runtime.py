from __future__ import annotations

from typing import Any, Optional

from app.events import event_bus
from app.schemas import Severity
from mcp_server import MCP_TOOL_REGISTRY


def get_strands_status() -> dict[str, Any]:
    """Verify AWS Strands Agents SDK (`strands-agents`) availability & MCP tool registration."""
    try:
        import strands

        return {
            "installed": True,
            "sdk": "strands-agents",
            "version": getattr(strands, "__version__", "1.x"),
            "registered_mcp_tools": list(MCP_TOOL_REGISTRY.keys()),
        }
    except Exception as exc:
        return {
            "installed": False,
            "sdk": "strands-agents",
            "error": str(exc),
            "registered_mcp_tools": list(MCP_TOOL_REGISTRY.keys()),
        }


async def emit_agent_handoff(
    from_agent: str,
    to_agent: str,
    message: str,
    domino_id: Optional[str] = None,
    node_ids: Optional[list[str]] = None,
    model_tier: str = "strands:a2a-handoff",
) -> None:
    """Emit structured Agent-to-Agent handoff telemetry rendered in Developer X-Ray Mode."""
    await event_bus.publish(
        agent_name=f"{from_agent} -> {to_agent}",
        tool_used="AWS Strands A2A Handoff",
        detail=message,
        severity=Severity.INFO,
        node_ids=node_ids or [],
        domino_id=domino_id,
        model_tier=model_tier,
        metadata={"handoff": True, "from_agent": from_agent, "to_agent": to_agent},
    )
