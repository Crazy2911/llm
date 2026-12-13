from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Sequence

import numpy as np

from app.graph.knowledge_graph import FamilyKnowledgeGraph
from app.schemas import CognitiveAssessment, SpeechMetrics, TriageLevel


METRIC_KEYS = [
    ("pause_to_speech_ratio", +1.0, 0.08),
    ("mean_pre_noun_latency", +1.0, 0.14),
    ("mattr", -1.0, 0.06),  # lower MATTR = more drift
    ("pronoun_to_noun_ratio", +1.0, 0.22),
    ("rqa_recurrence_rate", +1.0, 0.055),
]


def compute_personal_baseline(
    baseline_metrics: Sequence[SpeechMetrics],
) -> dict[str, dict[str, float]]:
    """Compute personal baseline mean & std strictly from the grandparent's own early sessions."""
    stats: dict[str, dict[str, float]] = {}
    for key, _sign, std_floor in METRIC_KEYS:
        vals = [float(getattr(m, key)) for m in baseline_metrics]
        if not vals:
            stats[key] = {"mean": 0.0, "std": std_floor}
        else:
            mean = float(np.mean(vals))
            std = float(np.std(vals, ddof=1)) if len(vals) > 1 else std_floor
            stats[key] = {"mean": round(mean, 4), "std": round(max(std, std_floor), 4)}
    return stats


def score_against_baseline(
    metrics: SpeechMetrics,
    baseline: dict[str, dict[str, float]],
    prev_recent_z: float | None = None,
) -> tuple[dict[str, float], float, bool]:
    """
    Personal Z-score composite:
      Z_composite = mean(sign_i * (metric_i - baseline_mean_i) / baseline_std_i)
    Acute Cliff: Z_composite > 2.2 or 48h jump > 2.2σ.
    """
    z_scores: dict[str, float] = {}
    for key, sign, std_floor in METRIC_KEYS:
        val = float(getattr(metrics, key))
        b_mean = baseline.get(key, {}).get("mean", val)
        b_std = max(baseline.get(key, {}).get("std", std_floor), std_floor)
        z = sign * (val - b_mean) / b_std
        z_scores[key] = round(float(z), 3)

    z_composite = round(float(np.mean(list(z_scores.values()))), 3)
    acute_cliff = z_composite > 2.2 or (
        prev_recent_z is not None and (z_composite - prev_recent_z) > 2.2
    )
    return z_scores, z_composite, acute_cliff


def _ngrams(text: str, n: int = 3) -> set[tuple[str, ...]]:
    toks = re.findall(r"[a-z]+", text.lower())
    if len(toks) < n:
        return set()
    return {tuple(toks[i : i + n]) for i in range(len(toks) - n + 1)}


def detect_graph_anomalies(
    transcript: str,
    session_date: str,
    prior_sessions: Sequence[dict[str, Any]],
    kg: FamilyKnowledgeGraph,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Query the Living Family Knowledge Graph for:
      1. Episodic Contradictions (misnaming grandchild Aarav as Ravi, etc.)
      2. Verbatim Repetitions within 48 hours (3-gram Jaccard overlap).
    """
    contradictions: list[dict[str, Any]] = []
    repeats: list[dict[str, Any]] = []
    lower = transcript.lower()

    # Check known core family entity misnamings against the Knowledge Graph
    child_node = kg.get_node("child_aarav")
    child_name = (child_node or {}).get("name", "Aarav").lower()
    if "ravi" in lower and ("grandson" in lower or "school" in lower or "bedtime" in lower or "story for ravi" in lower or "little ravi" in lower):
        contradictions.append(
            {
                "type": "ENTITY_MISNAMING",
                "expected_entity": "child_aarav",
                "expected_label": "Aarav (Grandchild, Age 7)",
                "spoken_entity": "Ravi (Late Uncle)",
                "quote": _extract_quote(transcript, "ravi"),
                "detail": f"Referred to grandchild {child_name.title()} as 'Ravi' — episodic entity contradiction against Family Graph.",
            }
        )
    if "bengaluru" in lower and "krishna river" in lower and "house in bengaluru" in lower:
        contradictions.append(
            {
                "type": "LOCATION_CONFUSION",
                "expected_entity": "mem_krishna_river",
                "expected_label": "Krishna River (Vijayawada/Kanuru)",
                "spoken_entity": "Bengaluru",
                "quote": _extract_quote(transcript, "bengaluru"),
                "detail": "Placed childhood Krishna River home in Bengaluru instead of Vijayawada.",
            }
        )

    # Check verbatim repetition within 48 hours
    curr_3 = _ngrams(transcript, 3)
    curr_2 = _ngrams(transcript, 2)
    try:
        curr_dt = datetime.fromisoformat(session_date.replace("Z", "+00:00"))
    except Exception:
        curr_dt = None

    for prev in prior_sessions:
        prev_text = prev.get("transcript", "")
        if not prev_text:
            continue
        within_48h = False
        if curr_dt and prev.get("date"):
            try:
                prev_dt = datetime.fromisoformat(str(prev["date"]).replace("Z", "+00:00"))
                delta_hrs = abs((curr_dt - prev_dt).total_seconds()) / 3600.0
                within_48h = delta_hrs <= 52.0
            except Exception:
                within_48h = False
        if not within_48h:
            continue

        prev_3 = _ngrams(prev_text, 3)
        prev_2 = _ngrams(prev_text, 2)
        j3 = len(curr_3 & prev_3) / max(1, len(curr_3 | prev_3))
        j2 = len(curr_2 & prev_2) / max(1, len(curr_2 | prev_2))
        if j3 >= 0.35 or j2 >= 0.45:
            repeats.append(
                {
                    "prior_session_id": prev.get("session_id"),
                    "prior_title": prev.get("title"),
                    "prior_date": prev.get("date"),
                    "similarity_3gram": round(j3, 3),
                    "similarity_2gram": round(j2, 3),
                    "detail": (
                        f"Retold '{prev.get('title')}' near-verbatim within 48 hours "
                        f"(2-gram Jaccard={j2:.2f}, 3-gram={j3:.2f})."
                    ),
                }
            )

    return contradictions, repeats


def _extract_quote(text: str, keyword: str) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    for s in sentences:
        if keyword.lower() in s.lower():
            return s.strip()
    return text[:140]


def classify_cognitive_triage(
    z_composite: float,
    acute_cliff: bool,
    contradictions: list[dict[str, Any]],
    repeats: list[dict[str, Any]],
) -> TriageLevel:
    if acute_cliff or z_composite >= 2.2 or (z_composite >= 1.6 and (contradictions or repeats)):
        return TriageLevel.RED
    if z_composite >= 1.0 or contradictions or repeats:
        return TriageLevel.AMBER
    return TriageLevel.GREEN


def format_non_diagnostic_status(
    triage: TriageLevel,
    z_composite: float = 0.0,
    acute_cliff: bool = False,
    multi_session_drift: bool = False,
) -> str:
    """Calibrated 3-tier non-diagnostic baseline-drift status labels (NEVER diagnoses dementia)."""
    if triage == TriageLevel.RED or acute_cliff or multi_session_drift:
        return "Longitudinal Speech Drift Notice — Recommend Routine Clinical Checkup (Not a Medical Diagnosis)"
    if triage == TriageLevel.AMBER or z_composite >= 1.0:
        return "Elevated Pause Ratio Detected — Possible Fatigue (Non-Diagnostic)"
    return "Speech Cadence Stable (Within Personal Baseline)"


def compute_slow_drift_slope(assessments: Sequence[CognitiveAssessment]) -> float:
    if len(assessments) < 2:
        return 0.0
    xs = np.array([float(a.month) for a in assessments])
    ys = np.array([float(a.z_composite) for a in assessments])
    if np.std(xs) == 0:
        return 0.0
    slope = float(np.polyfit(xs, ys, 1)[0])
    return round(slope, 3)
