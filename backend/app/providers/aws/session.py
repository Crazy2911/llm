from __future__ import annotations

import boto3
from app.config import settings
from app.graph.seed import app_state


def get_boto_session(region: str | None = None) -> boto3.Session:
    kwargs: dict[str, str] = {"region_name": region or settings.aws_region}
    if settings.aws_access_key_id and settings.aws_secret_access_key:
        kwargs["aws_access_key_id"] = settings.aws_access_key_id
        kwargs["aws_secret_access_key"] = settings.aws_secret_access_key
        if settings.aws_session_token:
            kwargs["aws_session_token"] = settings.aws_session_token
    return boto3.Session(**kwargs)


def track_aws_cost(usd_delta: float) -> float:
    """In-memory cost estimator to keep hackathon demos cleanly within $200 credit budget."""
    app_state.aws_cost_estimate_usd = round(app_state.aws_cost_estimate_usd + usd_delta, 5)
    return app_state.aws_cost_estimate_usd
