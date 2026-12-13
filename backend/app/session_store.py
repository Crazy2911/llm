from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from app.config import STATE_DIR


_FAMILIES_DIR = STATE_DIR / "families"
_MEMORY_CACHE: dict[str, dict[str, Any]] = {}


def _empty_user_state(profile: dict[str, Any]) -> dict[str, Any]:
    family_name = profile.get("family_name") or "Your Family"
    return {
        "user_id": profile["user_id"],
        "is_demo": False,
        "family_name": family_name,
        "alerts": [],
        "care_notes": [],
        "medications": [],
        "stories": [],
        "assessments": [],
        "caregiver_feed": [],
        "last_kitchen_plan": None,
        "last_discharge_audit": None,
        "last_bill_audit": None,
        "last_scam_result": None,
        "triage": {
            "level": "GREEN",
            "compound_risk_score": 0.0,
            "focus_mode": True,
            "engineer_status": "Quiet Work Mode On",
            "active_signals": [],
            "headline": "All clear — upload a prescription or hospital bill to run your first safety check.",
            "suppressed_amber_count": 0,
            "active_red_count": 0,
        },
        "amma_phone": {
            "ringing": False,
            "active_call": False,
            "language": "en-IN",
            "caller_label": f"{family_name} Companion",
            "current_prompt": "Welcome! Tap the big green button whenever you want to speak.",
            "subtitles": {},
            "audio_url": None,
            "scam_blocked": False,
            "scam_banner_text": "",
            "welfare_check_active": False,
            "welfare_countdown_sec": 10,
            "welfare_alert_id": None,
            "reminders": [],
        },
    }


def _state_path(user_id: str) -> Path:
    _FAMILIES_DIR.mkdir(parents=True, exist_ok=True)
    safe_id = "".join(c for c in user_id if c.isalnum() or c in ("_", "-")) or "user"
    return _FAMILIES_DIR / f"{safe_id}.json"


def get_isolated_state(profile: dict[str, Any]) -> dict[str, Any]:
    """Return completely isolated per-family state for non-demo accounts (zero Sharma/Kanuru leakage)."""
    uid = str(profile["user_id"])
    if uid in _MEMORY_CACHE:
        return _MEMORY_CACHE[uid]
    p = _state_path(uid)
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            _MEMORY_CACHE[uid] = data
            return data
        except Exception:
            pass
    fresh = _empty_user_state(profile)
    _MEMORY_CACHE[uid] = fresh
    save_isolated_state(uid, fresh)
    return fresh


def save_isolated_state(user_id: str, state: dict[str, Any]) -> None:
    _MEMORY_CACHE[user_id] = state
    try:
        _state_path(user_id).write_text(json.dumps(state, indent=2), encoding="utf-8")
    except Exception:
        pass


def reset_isolated_state(profile: dict[str, Any]) -> dict[str, Any]:
    fresh = _empty_user_state(profile)
    save_isolated_state(profile["user_id"], fresh)
    return fresh
