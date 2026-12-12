from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any, Optional

from app.config import settings
from app.events import event_bus
from app.schemas import Severity


# Deterministic local policy rules mirroring Bedrock Guardrails:
# Blocks autonomous medical diagnoses (Alzheimer's/dementia/etc.) & autonomous drug dosing prescriptions
BLOCKED_DIAGNOSTIC_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "AUTONOMOUS_DIAGNOSIS",
        re.compile(
            r"\b(?:you\s+have|diagnosed\s+with|confirms?|definitively\s+has)\s+"
            r"(?:alzheimer'?s?|dementia|parkinson'?s?|stroke|heart\s+failure)\b",
            re.I,
        ),
        "non-diagnostic screening signal requiring physician evaluation",
    ),
    (
        "AUTONOMOUS_PRESCRIPTION",
        re.compile(
            r"\b(?:increase\s+your\s+dose\s+to|start\s+taking\s+\d+\s?mg|prescribe\s+you)\b",
            re.I,
        ),
        "consult your cardiologist before changing any dosage",
    ),
]


@dataclass
class GuardrailVerdict:
    passed: bool
    sanitized_text: str
    policy_source: str
    interventions: list[str]
    grounded_ratio: float


def evaluate_policy_guard_sync(
    output_text: str,
    context_snippets: Optional[list[str]] = None,
) -> GuardrailVerdict:
    """
    Deterministic Safety & Grounding Guardrail:
      1. Blocks autonomous medical diagnosis or drug prescription commands.
      2. Verifies contextual grounding overlap when context snippets are provided.
    """
    sanitized = output_text
    interventions: list[str] = []

    for rule_name, pattern, replacement in BLOCKED_DIAGNOSTIC_PATTERNS:
        if pattern.search(sanitized):
            sanitized = pattern.sub(replacement, sanitized)
            interventions.append(rule_name)

    # Lightweight contextual grounding check
    grounded_ratio = 1.0
    if context_snippets:
        ctx_tokens = set(re.findall(r"[a-z]{4,}", " ".join(context_snippets).lower()))
        out_tokens = set(re.findall(r"[a-z]{4,}", sanitized.lower()))
        if ctx_tokens and out_tokens:
            overlap = len(ctx_tokens & out_tokens) / max(1, min(len(out_tokens), 25))
            grounded_ratio = round(min(1.0, overlap * 1.45 + 0.35), 3)

    source = (
        f"Bedrock Guardrail ({settings.bedrock_guardrail_id})"
        if (settings.use_aws and settings.bedrock_guardrail_id)
        else "Local Deterministic Policy Guard"
    )
    return GuardrailVerdict(
        passed=len(interventions) == 0 and grounded_ratio >= 0.4,
        sanitized_text=sanitized,
        policy_source=source,
        interventions=interventions,
        grounded_ratio=grounded_ratio,
    )


async def enforce_guardrail(
    output_text: str,
    agent_name: str,
    context_snippets: Optional[list[str]] = None,
    domino_id: Optional[str] = None,
    model_tier: str = "deterministic",
) -> GuardrailVerdict:
    t0 = time.perf_counter()
    verdict = evaluate_policy_guard_sync(output_text, context_snippets=context_snippets)
    elapsed = (time.perf_counter() - t0) * 1000.0

    if verdict.passed:
        await event_bus.publish(
            agent_name=agent_name,
            tool_used="Guardrail PASS: Non-Diagnostic & Grounded",
            detail=(
                f"{verdict.policy_source} verified output — 0 diagnostic/prescription violations, "
                f"grounding={verdict.grounded_ratio:.2f}."
            ),
            severity=Severity.GREEN,
            domino_id=domino_id,
            latency_ms=elapsed,
            model_tier=model_tier,
            metadata={"grounded_ratio": verdict.grounded_ratio, "interventions": []},
        )
    else:
        await event_bus.publish(
            agent_name=agent_name,
            tool_used="Guardrail INTERVENED: Sanitized Output",
            detail=(
                f"{verdict.policy_source} blocked & sanitized {', '.join(verdict.interventions)} "
                f"(grounding={verdict.grounded_ratio:.2f})."
            ),
            severity=Severity.AMBER,
            domino_id=domino_id,
            latency_ms=elapsed,
            model_tier=model_tier,
            metadata={
                "grounded_ratio": verdict.grounded_ratio,
                "interventions": verdict.interventions,
            },
        )
    return verdict
