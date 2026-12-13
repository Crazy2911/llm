from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from typing import Any, Optional

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.config import STATE_DIR, settings

router = APIRouter(prefix="/api/auth", tags=["auth"])

_USERS_FILE = STATE_DIR / "users.json"
_TOKEN_TTL_SEC = 7 * 24 * 3600  # 7 days

DEMO_FAMILY_PROFILE: dict[str, Any] = {
    "user_id": "demo_kanuru_family",
    "parent_name": "Rahul Sharma",
    "family_name": "Sharma Family (Kanuru)",
    "city": "Vijayawada (Kanuru)",
    "email": "rahul@kutumbos.demo",
    "members": ["Rahul", "Savitri Devi", "Aarav"],
    "is_demo": True,
}


class RegisterRequest(BaseModel):
    parent_name: str = Field(min_length=1, max_length=80)
    family_name: str = Field(min_length=1, max_length=100)
    city: str = Field(default="Vijayawada", max_length=80)
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=4, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=1, max_length=128)


def _hash_password(password: str, salt_hex: Optional[str] = None) -> tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return salt.hex(), digest.hex()


def _verify_password(password: str, salt_hex: str, expected_hash: str) -> bool:
    _, actual_hash = _hash_password(password, salt_hex)
    return hmac.compare_digest(actual_hash, expected_hash)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)


def sign_session_token(profile: dict[str, Any]) -> str:
    now = int(time.time())
    payload = {
        "sub": profile["user_id"],
        "email": profile["email"],
        "parent_name": profile["parent_name"],
        "family_name": profile["family_name"],
        "city": profile.get("city", "Vijayawada"),
        "members": profile.get("members", [profile["parent_name"]]),
        "is_demo": bool(profile.get("is_demo", False)),
        "iat": now,
        "exp": now + _TOKEN_TTL_SEC,
    }
    header_b64 = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(settings.auth_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def verify_session_token(token: str) -> Optional[dict[str, Any]]:
    try:
        parts = token.strip().split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(settings.auth_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return {
            "user_id": payload["sub"],
            "email": payload["email"],
            "parent_name": payload["parent_name"],
            "family_name": payload["family_name"],
            "city": payload.get("city", "Vijayawada"),
            "members": payload.get("members", [payload["parent_name"]]),
            "is_demo": bool(payload.get("is_demo", False)),
        }
    except Exception:
        return None


def _load_users() -> dict[str, dict[str, Any]]:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    users: dict[str, dict[str, Any]] = {}
    if _USERS_FILE.exists():
        try:
            users = json.loads(_USERS_FILE.read_text(encoding="utf-8"))
        except Exception:
            users = {}
    # Always ensure pre-seeded demo account can also log in via email/password if desired
    demo_email = DEMO_FAMILY_PROFILE["email"]
    if demo_email not in users:
        salt_hex, pw_hash = _hash_password("kanuru2026")
        users[demo_email] = {
            **DEMO_FAMILY_PROFILE,
            "salt": salt_hex,
            "password_hash": pw_hash,
        }
        _save_users(users)
    return users


def _save_users(users: dict[str, dict[str, Any]]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    _USERS_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")


def _public_profile(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "user_id": record["user_id"],
        "parent_name": record["parent_name"],
        "family_name": record["family_name"],
        "city": record.get("city", "Vijayawada"),
        "email": record["email"],
        "members": record.get("members", [record["parent_name"]]),
        "is_demo": bool(record.get("is_demo", False)),
    }


@router.post("/register")
async def auth_register(body: RegisterRequest):
    email = body.email.strip().lower()
    users = _load_users()
    if email in users:
        raise HTTPException(status_code=409, detail="A family account with this email already exists. Please sign in.")
    salt_hex, pw_hash = _hash_password(body.password)
    record = {
        "user_id": f"fam_{uuid.uuid4().hex[:10]}",
        "parent_name": body.parent_name.strip(),
        "family_name": body.family_name.strip(),
        "city": body.city.strip() or "Vijayawada",
        "email": email,
        "members": [body.parent_name.strip(), "Savitri Devi", "Aarav"],
        "is_demo": False,
        "salt": salt_hex,
        "password_hash": pw_hash,
    }
    users[email] = record
    _save_users(users)
    profile = _public_profile(record)
    token = sign_session_token(profile)
    return {"token": token, "profile": profile}


@router.post("/login")
async def auth_login(body: LoginRequest):
    email = body.email.strip().lower()
    users = _load_users()
    record = users.get(email)
    if not record or not _verify_password(body.password, record["salt"], record["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    profile = _public_profile(record)
    token = sign_session_token(profile)
    return {"token": token, "profile": profile}


@router.post("/demo")
async def auth_demo():
    """One-Click Judge Demo Access: immediately mints a signed session token for the Kanuru Demo Family."""
    _load_users()
    token = sign_session_token(DEMO_FAMILY_PROFILE)
    return {"token": token, "profile": DEMO_FAMILY_PROFILE}


@router.get("/me")
async def auth_me(
    authorization: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
):
    raw_token = ""
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization[7:].strip()
    elif token:
        raw_token = token.strip()
    if not raw_token:
        raise HTTPException(status_code=401, detail="Missing Bearer token.")
    profile = verify_session_token(raw_token)
    if not profile:
        raise HTTPException(status_code=401, detail="Invalid or expired session token.")
    return {"authenticated": True, "profile": profile}
