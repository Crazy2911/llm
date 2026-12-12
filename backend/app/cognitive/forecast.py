from __future__ import annotations

from typing import Any, Sequence
import numpy as np

from app.schemas import CognitiveAssessment


def forecast_cognitive_trajectory(
    assessments: Sequence[CognitiveAssessment],
    horizon_months: int = 6,
) -> dict[str, Any]:
    """
    6-Month Cognitive Trajectory Forecast (Months M+1 .. M+6) with 80% / 95% confidence bands.
    Uses damped Holt-Winters double exponential smoothing (statistical Chronos-compatible output)
    for Developer X-Ray Mode. Strictly non-diagnostic trend projection.
    """
    if not assessments:
        return {"engine": "Holt-Winters Damped Forecast", "points": []}

    # Aggregate mean Z-score per observed month
    by_month: dict[int, list[float]] = {}
    for a in assessments:
        by_month.setdefault(int(a.month), []).append(float(a.z_composite))

    months = sorted(by_month.keys())
    series = [float(np.mean(by_month[m])) for m in months]
    last_m = months[-1]

    # Damped Holt linear trend smoothing (alpha=0.55, beta=0.35, phi=0.82 damping)
    alpha, beta, phi = 0.55, 0.35, 0.82
    level = series[0]
    trend = (series[1] - series[0]) if len(series) > 1 else 0.12
    residuals: list[float] = []

    for y in series[1:]:
        pred = level + phi * trend
        residuals.append(y - pred)
        new_level = alpha * y + (1.0 - alpha) * pred
        new_trend = beta * (new_level - level) + (1.0 - beta) * phi * trend
        level, trend = new_level, new_trend

    sigma = float(np.std(residuals)) if len(residuals) >= 2 else 0.35
    sigma = max(0.28, min(1.2, sigma))

    points: list[dict[str, Any]] = []
    phi_sum = 0.0
    for step in range(1, horizon_months + 1):
        phi_sum += phi**step
        yhat = round(float(level + phi_sum * trend), 2)
        spread_80 = round(1.28 * sigma * (step**0.55), 2)
        spread_95 = round(1.96 * sigma * (step**0.55), 2)
        points.append(
            {
                "month": last_m + step,
                "label": f"M{last_m + step} (Proj)",
                "z_forecast": yhat,
                "lower_80": round(yhat - spread_80, 2),
                "upper_80": round(yhat + spread_80, 2),
                "lower_95": round(yhat - spread_95, 2),
                "upper_95": round(yhat + spread_95, 2),
                "is_forecast": True,
            }
        )

    return {
        "engine": "Chronos / Holt-Winters 6-Mo Forecast",
        "horizon_months": horizon_months,
        "points": points,
    }
