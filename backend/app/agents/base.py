from __future__ import annotations

from typing import Any, Optional

from app.events import event_bus
from app.graph.seed import app_state
from app.schemas import Severity


class BaseAgent:
    name: str = "BaseAgent"

    async def emit(
        self,
        tool_used: str,
        detail: str,
        severity: Severity = Severity.INFO,
        status: str = "completed",
        node_ids: Optional[list[str]] = None,
        domino_id: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
        latency_ms: Optional[float] = None,
        model_tier: str = "deterministic",
        family_id: Optional[str] = None,
        target_agent: Optional[str] = None,
    ) -> None:
        await event_bus.publish(
            agent_name=self.name,
            tool_used=tool_used,
            detail=detail,
            severity=severity,
            status=status,
            node_ids=node_ids,
            domino_id=domino_id,
            metadata=metadata,
            latency_ms=latency_ms,
            model_tier=model_tier,
            family_id=family_id,
            target_agent=target_agent,
        )

    @property
    def kg(self):
        return app_state.kg
