from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import settings
from app.events import event_bus
from app.graph.seed import app_state
from app.providers.factory import providers
from app.providers.fallback import with_fallback
from app.schemas import AlertItem, Severity, TriageLevel


def recompute_triage(
    new_signal: Optional[dict[str, Any]] = None,
) -> None:
    """
    Compound-risk scoring:
      risk = 1 - prod(1 - r_i * w_i)
    Thresholds: GREEN < 0.35 <= AMBER < 0.70 <= RED.
    Zero-Noise Focus Mode: AMBER alerts are logged silently; ONLY RED interrupts Rahul.
    """
    t = app_state.triage
    if new_signal:
        # Replace existing signal from same agent+key if present
        sig_key = f"{new_signal.get('agent')}:{new_signal.get('key', new_signal.get('signal'))}"
        t.active_signals = [
            s for s in t.active_signals
            if f"{s.get('agent')}:{s.get('key', s.get('signal'))}" != sig_key
        ]
        t.active_signals.append(new_signal)

    prod_safe = 1.0
    red_count = 0
    amber_count = 0
    for sig in t.active_signals:
        r = max(0.0, min(0.98, float(sig.get("risk", 0.1))))
        w = max(0.2, min(1.0, float(sig.get("weight", 1.0))))
        prod_safe *= (1.0 - r * w)
        sev = str(sig.get("severity", "GREEN")).upper()
        if sev == "RED":
            red_count += 1
        elif sev == "AMBER":
            amber_count += 1

    compound = round(1.0 - prod_safe, 3)
    t.compound_risk_score = compound
    t.active_red_count = red_count
    t.suppressed_amber_count = amber_count if t.focus_mode else 0

    if red_count > 0 or compound >= 0.70:
        t.level = TriageLevel.RED
        latest_red = next(
            (s for s in reversed(t.active_signals) if str(s.get("severity")).upper() == "RED"),
            t.active_signals[-1] if t.active_signals else None,
        )
        t.headline = (
            f"RED ALERT — Focus Mode Overridden: {latest_red['signal']}"
            if latest_red
            else "RED ALERT — Immediate family action required."
        )
    elif amber_count > 0 or compound >= 0.35:
        t.level = TriageLevel.AMBER
        t.headline = (
            f"AMBER — {amber_count} item(s) autonomously triaged; Rahul's Focus Mode undisturbed."
            if t.focus_mode
            else f"AMBER — {amber_count} advisory item(s) ready for review."
        )
    else:
        t.level = TriageLevel.GREEN
        t.headline = "All life-safety rails GREEN. Zero interruptions needed."


async def register_alert(
    agent_name: str,
    severity: TriageLevel,
    title: str,
    detail: str,
    risk: float,
    node_ids: Optional[list[str]] = None,
    domino_id: Optional[str] = None,
    action_url: Optional[str] = None,
    dispatch_sns: bool = False,
    metadata: Optional[dict[str, Any]] = None,
) -> AlertItem:
    suppressed = severity == TriageLevel.AMBER and app_state.triage.focus_mode
    alert = AlertItem(
        id=f"alrt_{uuid.uuid4().hex[:8]}",
        timestamp=datetime.now(timezone.utc).isoformat(),
        agent_name=agent_name,
        severity=severity,
        title=title,
        detail=detail,
        suppressed_in_focus=suppressed,
        action_url=action_url,
        metadata=metadata or {},
    )
    app_state.alerts.insert(0, alert)

    # Record Alert node on Knowledge Graph
    app_state.kg.upsert_node(
        alert.id,
        "Alert",
        title[:36],
        severity=severity.value,
        agent_name=agent_name,
        detail=detail,
    )
    for nid in (node_ids or ["grandparent_savitri"]):
        if app_state.kg.get_node(nid):
            app_state.kg.add_edge(nid, alert.id, "TRIGGERED", severity=severity.value)
    app_state.kg.save_local()

    recompute_triage(
        {
            "agent": agent_name,
            "key": title[:28],
            "signal": title,
            "risk": risk,
            "weight": 1.0,
            "severity": severity.value,
        }
    )

    # Persist to store provider (DynamoDB when USE_AWS=true, JSON locally)
    async def _aws_put() -> None:
        if providers.aws_store:
            await providers.aws_store.put_record("alerts", alert.id, alert.model_dump())
        else:
            raise RuntimeError("AWS DynamoDB not configured")

    async def _local_put() -> None:
        await providers.store.put_record("alerts", alert.id, alert.model_dump())

    await with_fallback(
        _aws_put,
        _local_put,
        agent_name="TriageEngine",
        primary_tool="AWS DynamoDB",
        fallback_tool="Local JSON-Store",
        domino_id=domino_id,
    )

    if severity == TriageLevel.RED and dispatch_sns:
        recipients = [settings.alert_engineer_email, settings.alert_engineer_phone, settings.alert_neighbor_phone]

        async def _aws_sns() -> dict[str, Any]:
            if providers.aws_notify:
                return await providers.aws_notify.send_red_alert(
                    subject=f"[KutumbOS RED ALERT] {title}",
                    message=f"{detail}\nAction: {action_url or 'Open KutumbOS Mission Control'}",
                    recipients=recipients,
                )
            raise RuntimeError("AWS SNS not configured")

        async def _local_sns() -> dict[str, Any]:
            return await providers.notify.send_red_alert(
                subject=f"[KutumbOS RED ALERT] {title}",
                message=detail,
                recipients=recipients,
            )

        res, tool_used = await with_fallback(
            _aws_sns,
            _local_sns,
            agent_name="TriageEngine",
            primary_tool="AWS SNS",
            fallback_tool="Local Alert-Dispatch",
            domino_id=domino_id,
        )
        await event_bus.publish(
            agent_name="TriageEngine",
            tool_used=tool_used,
            detail=f"RED ALERT dispatched to Rahul & Ramesh Uncle: {title}",
            severity=Severity.RED,
            status="alert",
            node_ids=[alert.id, "caregiver_rahul", "caregiver_ramesh"],
            domino_id=domino_id,
            metadata=res,
        )

    return alert
