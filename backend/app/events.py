from __future__ import annotations

import asyncio
import contextvars
import json
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Optional

from app.schemas import AgentEvent, Severity


current_trace_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "current_trace_id", default=""
)


def new_trace_id(prefix: str = "tr") -> str:
    tid = f"{prefix}_{uuid.uuid4().hex[:10]}"
    current_trace_id.set(tid)
    return tid


def get_active_trace_id(domino_id: Optional[str] = None) -> str:
    existing = current_trace_id.get()
    if existing:
        return existing
    if domino_id:
        return f"tr_{domino_id}"
    return f"tr_{uuid.uuid4().hex[:8]}"


class EventBus:
    """In-process pub/sub event bus powering the real-time SSE Live Agent Activity Log."""

    def __init__(self, max_history: int = 500) -> None:
        self._history: deque[AgentEvent] = deque(maxlen=max_history)
        self._subscribers: set[asyncio.Queue[AgentEvent]] = set()
        self._last_ts_monotonic: float = time.perf_counter()

    @property
    def history(self) -> list[AgentEvent]:
        return list(self._history)

    def clear(self) -> None:
        self._history.clear()

    def _compute_latency(self, latency_ms: Optional[float]) -> float:
        now = time.perf_counter()
        if latency_ms is not None and latency_ms >= 0.0:
            self._last_ts_monotonic = now
            return round(float(latency_ms), 1)
        delta = min(4500.0, max(1.2, (now - self._last_ts_monotonic) * 1000.0))
        self._last_ts_monotonic = now
        return round(delta, 1)

    @staticmethod
    def _is_visible_to(evt: AgentEvent, family_id: Optional[str]) -> bool:
        if family_id and family_id != "demo_kanuru_family":
            return evt.family_id == family_id
        return evt.family_id in (None, "", "demo_kanuru_family")

    def history_for_family(self, family_id: Optional[str] = None, limit: int = 100) -> list[AgentEvent]:
        filtered = [evt for evt in self._history if self._is_visible_to(evt, family_id)]
        return filtered[-limit:]

    async def publish(
        self,
        agent_name: str,
        tool_used: str,
        detail: str,
        severity: Severity = Severity.INFO,
        status: str = "completed",
        node_ids: Optional[list[str]] = None,
        domino_id: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
        trace_id: Optional[str] = None,
        latency_ms: Optional[float] = None,
        model_tier: str = "deterministic",
        family_id: Optional[str] = None,
        target_agent: Optional[str] = None,
    ) -> AgentEvent:
        meta = dict(metadata or {})
        resolved_family_id = family_id or (str(meta.get("family_id")) if meta.get("family_id") else None)
        resolved_target = target_agent or (str(meta.get("target_agent")) if meta.get("target_agent") else None)
        event = AgentEvent(
            id=f"evt_{uuid.uuid4().hex[:10]}",
            timestamp=datetime.now(timezone.utc).isoformat(),
            agent_name=agent_name,
            tool_used=tool_used,
            status=status,
            detail=detail,
            severity=severity,
            node_ids=node_ids or [],
            domino_id=domino_id,
            family_id=resolved_family_id,
            target_agent=resolved_target,
            trace_id=trace_id or get_active_trace_id(domino_id),
            latency_ms=self._compute_latency(latency_ms),
            model_tier=model_tier,
            metadata=meta,
        )
        self._history.append(event)
        dead: list[asyncio.Queue[AgentEvent]] = []
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                dead.append(queue)
        for q in dead:
            self._subscribers.discard(q)
        return event

    def publish_sync(
        self,
        agent_name: str,
        tool_used: str,
        detail: str,
        severity: Severity = Severity.INFO,
        status: str = "completed",
        node_ids: Optional[list[str]] = None,
        domino_id: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
        trace_id: Optional[str] = None,
        latency_ms: Optional[float] = None,
        model_tier: str = "deterministic",
        family_id: Optional[str] = None,
        target_agent: Optional[str] = None,
    ) -> AgentEvent:
        meta = dict(metadata or {})
        resolved_family_id = family_id or (str(meta.get("family_id")) if meta.get("family_id") else None)
        resolved_target = target_agent or (str(meta.get("target_agent")) if meta.get("target_agent") else None)
        event = AgentEvent(
            id=f"evt_{uuid.uuid4().hex[:10]}",
            timestamp=datetime.now(timezone.utc).isoformat(),
            agent_name=agent_name,
            tool_used=tool_used,
            status=status,
            detail=detail,
            severity=severity,
            node_ids=node_ids or [],
            domino_id=domino_id,
            family_id=resolved_family_id,
            target_agent=resolved_target,
            trace_id=trace_id or get_active_trace_id(domino_id),
            latency_ms=self._compute_latency(latency_ms),
            model_tier=model_tier,
            metadata=meta,
        )
        self._history.append(event)
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass
        return event

    async def subscribe(self, replay: int = 50, family_id: Optional[str] = None) -> AsyncIterator[str]:
        queue: asyncio.Queue[AgentEvent] = asyncio.Queue(maxsize=256)
        self._subscribers.add(queue)
        try:
            recent = self.history_for_family(family_id=family_id, limit=replay)
            for evt in recent:
                yield f"id: {evt.id}\nevent: agent_event\ndata: {evt.model_dump_json()}\n\n"
            while True:
                try:
                    evt = await asyncio.wait_for(queue.get(), timeout=15.0)
                    if not self._is_visible_to(evt, family_id):
                        continue
                    yield f"id: {evt.id}\nevent: agent_event\ndata: {evt.model_dump_json()}\n\n"
                except asyncio.TimeoutError:
                    heartbeat = json.dumps(
                        {"type": "heartbeat", "timestamp": datetime.now(timezone.utc).isoformat()}
                    )
                    yield f"event: heartbeat\ndata: {heartbeat}\n\n"
        finally:
            self._subscribers.discard(queue)


event_bus = EventBus()
