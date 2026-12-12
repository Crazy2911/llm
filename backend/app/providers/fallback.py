from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable, TypeVar

from app.config import settings
from app.events import event_bus
from app.schemas import Severity

T = TypeVar("T")


async def with_fallback(
    primary_fn: Callable[[], Awaitable[T]],
    fallback_fn: Callable[[], Awaitable[T]],
    agent_name: str,
    primary_tool: str,
    fallback_tool: str,
    timeout_sec: float | None = None,
    domino_id: str | None = None,
) -> tuple[T, str]:
    """
    Execute primary (typically AWS) provider with timeout & automatic graceful degradation.
    Returns (result, actual_tool_used).
    """
    t = timeout_sec or settings.external_api_timeout_sec
    if not settings.use_aws:
        return await fallback_fn(), fallback_tool

    try:
        res = await asyncio.wait_for(primary_fn(), timeout=t)
        return res, primary_tool
    except Exception as exc:
        if not settings.demo_resilience_mode:
            raise
        await event_bus.publish(
            agent_name=agent_name,
            tool_used=f"{primary_tool} -> {fallback_tool}",
            status="fallback",
            detail=f"Graceful fallback engaged ({type(exc).__name__}: {str(exc)[:110]}). Continuing with {fallback_tool}.",
            severity=Severity.INFO,
            domino_id=domino_id,
        )
        return await fallback_fn(), fallback_tool
