from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from typing import Any, Literal, Optional

from fastapi import APIRouter, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.config import STATE_DIR, settings
from app.session_store import reset_isolated_state

router = APIRouter(prefix="/api/auth", tags=["auth"])

_USERS_FILE = STATE_DIR / "users.json"
_TOKEN_TTL_SEC = 7 * 24 * 3600  # 7 days


class MemberProfile(BaseModel):
    id: str = Field(default_factory=lambda: f"mem_{uuid.uuid4().hex[:8]}")
    role: Literal["elder", "child", "adult"] = "elder"
    name: str = Field(min_length=1, max_length=80)
    age: int = Field(ge=0, le=120)
    gender: Literal["Male", "Female"] = "Female"
    blood_group: str = Field(default="O+", max_length=8)
    city: str = Field(default="", max_length=80)
    state: str = Field(default="Andhra Pradesh", max_length=80)
    allergens: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    grade: Optional[str] = None


class CaregiverProfile(BaseModel):
    id: str = Field(default_factory=lambda: f"cg_{uuid.uuid4().hex[:8]}")
    name: str = Field(min_length=1, max_length=80)
    role: Literal["Home Attendant", "Cook", "School Van / Driver", "Backup Neighbor", "Family Doctor"] = "Home Attendant"
    phone: str = Field(default="", max_length=32)


DEMO_FAMILY_PROFILE: dict[str, Any] = {
    "user_id": "demo_kanuru_family",
    "parent_name": "Rahul Sharma",
    "family_name": "Sharma Family (Kanuru)",
    "city": "Bengaluru",
    "state": "Karnataka",
    "email": "rahul@kutumbos.demo",
    "is_demo": True,
    "living_arrangement": "remote",
    "members": [
        {
            "id": "grandparent_savitri",
            "role": "elder",
            "name": "Savitri Devi",
            "age": 72,
            "gender": "Female",
            "blood_group": "B+",
            "city": "Vijayawada",
            "state": "Andhra Pradesh",
            "allergens": [],
            "conditions": ["Hypertension", "Mild Asthma", "Type 2 Diabetes"],
            "grade": None,
        },
        {
            "id": "child_aarav",
            "role": "child",
            "name": "Aarav",
            "age": 7,
            "gender": "Male",
            "blood_group": "O+",
            "city": "Bengaluru",
            "state": "Karnataka",
            "allergens": ["Peanuts"],
            "conditions": [],
            "grade": "Grade 2",
        },
    ],
    "caregivers": [
        {"name": "Lakshmi", "role": "Home Attendant", "phone": "+91 98480 11223"},
        {"name": "Ramesh Uncle", "role": "Backup Neighbor", "phone": "+91 98480 12345"},
        {"name": "School Van #4", "role": "School Van / Driver", "phone": "+91 98450 33445"},
    ],
}


class SignupRequest(BaseModel):
    parent_name: str = Field(min_length=1, max_length=80)
    family_name: str = Field(min_length=1, max_length=100)
    city: str = Field(default="Hyderabad", max_length=80)
    state: str = Field(default="Telangana", max_length=80)
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=4, max_length=128)
    living_arrangement: Literal["co_located", "remote"] = "co_located"
    members: list[MemberProfile] = Field(default_factory=list)
    caregivers: list[CaregiverProfile] = Field(default_factory=list)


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


def load_users() -> dict[str, dict[str, Any]]:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    users: dict[str, dict[str, Any]] = {}
    if _USERS_FILE.exists():
        try:
            users = json.loads(_USERS_FILE.read_text(encoding="utf-8"))
        except Exception:
            users = {}
    demo_email = DEMO_FAMILY_PROFILE["email"]
    if demo_email not in users or not isinstance(users[demo_email].get("members", [None])[0], dict):
        salt_hex, pw_hash = _hash_password("kanuru2026")
        users[demo_email] = {
            **DEMO_FAMILY_PROFILE,
            "salt": salt_hex,
            "password_hash": pw_hash,
        }
        save_users(users)
    return users


def save_users(users: dict[str, dict[str, Any]]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    _USERS_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")
    try:
        from services.supabase_service import supabase_service

        if supabase_service.is_configured:
            for rec in users.values():
                if isinstance(rec, dict) and rec.get("user_id"):
                    supabase_service.upsert_family_sync(rec["user_id"], public_profile(rec))
    except Exception:
        pass


def public_profile(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "user_id": record["user_id"],
        "parent_name": record["parent_name"],
        "family_name": record["family_name"],
        "city": record.get("city", ""),
        "state": record.get("state", ""),
        "email": record["email"],
        "is_demo": bool(record.get("is_demo", False)),
        "living_arrangement": record.get("living_arrangement", "co_located"),
        "members": record.get("members", []),
        "caregivers": record.get("caregivers", []),
    }


def sign_session_token(profile: dict[str, Any]) -> str:
    now = int(time.time())
    payload = {
        "sub": profile["user_id"],
        "email": profile["email"],
        "parent_name": profile["parent_name"],
        "family_name": profile["family_name"],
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

        email = str(payload.get("email", "")).lower()
        if payload.get("is_demo") or payload.get("sub") == DEMO_FAMILY_PROFILE["user_id"]:
            users = load_users()
            rec = users.get(DEMO_FAMILY_PROFILE["email"], DEMO_FAMILY_PROFILE)
            return public_profile(rec)

        users = load_users()
        rec = users.get(email)
        if rec:
            return public_profile(rec)
        return {
            "user_id": payload["sub"],
            "email": email,
            "parent_name": payload.get("parent_name", "Parent"),
            "family_name": payload.get("family_name", "Family"),
            "city": "",
            "state": "",
            "is_demo": bool(payload.get("is_demo", False)),
            "living_arrangement": "co_located",
            "members": [],
            "caregivers": [],
        }
    except Exception:
        return None


def resolve_request_profile(request: Request) -> Optional[dict[str, Any]]:
    """Resolve authenticated user profile from Authorization Bearer header or ?token= query param."""
    raw_token = ""
    auth_hdr = request.headers.get("authorization") or request.headers.get("Authorization") or ""
    if auth_hdr.lower().startswith("bearer "):
        raw_token = auth_hdr[7:].strip()
    elif request.query_params.get("token"):
        raw_token = str(request.query_params.get("token")).strip()
    if not raw_token:
        return None
    return verify_session_token(raw_token)


def is_non_demo_session(profile: Optional[dict[str, Any]]) -> bool:
    return bool(profile is not None and not profile.get("is_demo", False))


def update_user_record(email: str, updates: dict[str, Any]) -> Optional[dict[str, Any]]:
    users = load_users()
    rec = users.get(email.lower())
    if not rec:
        return None
    rec.update(updates)
    users[email.lower()] = rec
    save_users(users)
    return public_profile(rec)


async def _do_signup(body: SignupRequest) -> dict[str, Any]:
    email = body.email.strip().lower()
    users = load_users()
    if email in users:
        raise HTTPException(
            status_code=409,
            detail="A family account with this email already exists. Please sign in.",
        )

    members_out: list[dict[str, Any]] = []
    for m in body.members:
        md = m.model_dump()
        if body.living_arrangement == "co_located":
            md["city"] = md["city"] or body.city.strip()
            md["state"] = md["state"] or body.state.strip()
        else:
            md["city"] = md["city"] or body.city.strip()
            md["state"] = md["state"] or body.state.strip()
        members_out.append(md)

    caregivers_out = [c.model_dump() for c in body.caregivers[:3]]

    salt_hex, pw_hash = _hash_password(body.password)
    record = {
        "user_id": f"fam_{uuid.uuid4().hex[:10]}",
        "parent_name": body.parent_name.strip(),
        "family_name": body.family_name.strip(),
        "city": body.city.strip(),
        "state": body.state.strip(),
        "email": email,
        "is_demo": False,
        "living_arrangement": body.living_arrangement,
        "members": members_out,
        "caregivers": caregivers_out,
        "salt": salt_hex,
        "password_hash": pw_hash,
    }
    users[email] = record
    save_users(users)
    prof = public_profile(record)
    # Initialize strictly empty isolated state (zero Sharma/Kanuru demo leakage!)
    reset_isolated_state(prof)
    token = sign_session_token(prof)
    return {"token": token, "profile": prof}


@router.post("/signup")
async def auth_signup(body: SignupRequest):
    """Create a brand-new family account with strict is_demo=False isolation."""
    return await _do_signup(body)


@router.post("/register")
async def auth_register(body: SignupRequest):
    """Alias for /api/auth/signup for backwards compatibility."""
    return await _do_signup(body)


@router.post("/login")
async def auth_login(body: LoginRequest):
    email = body.email.strip().lower()
    users = load_users()
    record = users.get(email)
    if not record or not _verify_password(body.password, record["salt"], record["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    prof = public_profile(record)
    token = sign_session_token(prof)
    return {"token": token, "profile": prof}


@router.post("/demo")
async def auth_demo():
    """One-Click Judge Demo Access: sets is_demo=True and loads the pre-seeded Sharma Family."""
    users = load_users()
    rec = users.get(DEMO_FAMILY_PROFILE["email"], DEMO_FAMILY_PROFILE)
    prof = public_profile(rec)
    token = sign_session_token(prof)
    return {"token": token, "profile": prof}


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
    prof = verify_session_token(raw_token)
    if not prof:
        raise HTTPException(status_code=401, detail="Invalid or expired session token.")
    return {"authenticated": True, "profile": prof}
