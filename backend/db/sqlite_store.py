from __future__ import annotations

import json
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from app.config import SQLITE_DB_PATH

_LOCK = threading.RLock()


class KutumbSQLiteStore:
    """
    Thread-safe 13-table local SQLite persistence (`backend/data/kutumbos.db`) backing KutumbOS v2
    with strict per-family (`family_id`) multi-tenant isolation:
      families, members, caregivers, documents, medications, dose_logs, lab_results,
      vault_items, alerts, care_notes, stories, medical_graph_edges, cognitive_logs.
    """

    def __init__(self, db_path: Path = SQLITE_DB_PATH) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self.ensure_demo_seeded()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with _LOCK, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS families (
                    id TEXT PRIMARY KEY,
                    family_name TEXT NOT NULL,
                    parent_name TEXT NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT DEFAULT '',
                    is_demo INTEGER DEFAULT 0,
                    living_arrangement TEXT DEFAULT 'co_located',
                    base_city TEXT DEFAULT '',
                    base_state TEXT DEFAULT '',
                    payload_json TEXT DEFAULT '{}',
                    updated_at TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS members (
                    id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    name TEXT NOT NULL,
                    age INTEGER DEFAULT 0,
                    gender TEXT DEFAULT 'Female',
                    blood_group TEXT DEFAULT 'O+',
                    city TEXT DEFAULT '',
                    state TEXT DEFAULT '',
                    allergens_json TEXT DEFAULT '[]',
                    conditions_json TEXT DEFAULT '[]',
                    grade TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS caregivers (
                    id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    phone TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL,
                    member_id TEXT DEFAULT '',
                    doc_name TEXT NOT NULL,
                    corpus_type TEXT NOT NULL,
                    pii_scrubbed INTEGER DEFAULT 0,
                    chunks_count INTEGER DEFAULT 0,
                    effective_date TEXT DEFAULT '',
                    created_at TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS medications (
                    id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL,
                    member_id TEXT NOT NULL,
                    brand_name TEXT NOT NULL,
                    generic_salt TEXT NOT NULL,
                    dosage TEXT DEFAULT '',
                    schedule_code TEXT DEFAULT '1-0-0',
                    slots_json TEXT DEFAULT '["Morning"]',
                    days_remaining INTEGER DEFAULT 14,
                    source TEXT DEFAULT 'home',
                    active INTEGER DEFAULT 1,
                    updated_at TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS dose_logs (
                    id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL,
                    member_id TEXT NOT NULL,
                    medication_id TEXT NOT NULL,
                    med_name TEXT NOT NULL,
                    slot TEXT NOT NULL,
                    log_date TEXT NOT NULL,
                    status TEXT NOT NULL,
                    logged_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS lab_results (
                    id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL,
                    member_id TEXT NOT NULL,
                    test_name TEXT NOT NULL,
                    value REAL NOT NULL,
                    unit TEXT NOT NULL,
                    test_date TEXT NOT NULL,
                    status TEXT DEFAULT 'normal',
                    doc_name TEXT DEFAULT '',
                    notes TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS vault_items (
                    id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    title TEXT NOT NULL,
                    provider TEXT DEFAULT '',
                    policy_number TEXT DEFAULT '',
                    expiry_date TEXT DEFAULT '',
                    nominee TEXT DEFAULT '',
                    coverage_inr INTEGER DEFAULT 0,
                    doc_name TEXT DEFAULT '',
                    summary TEXT DEFAULT '',
                    created_at TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS alerts (
                    id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    title TEXT NOT NULL,
                    detail TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS care_notes (
                    id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    message TEXT NOT NULL,
                    severity TEXT DEFAULT 'GREEN',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS stories (
                    id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    transcript TEXT DEFAULT '',
                    audio_url TEXT DEFAULT '',
                    movie_url TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS medical_graph_edges (
                    id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    source_label TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    relation TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    target_label TEXT NOT NULL,
                    target_type TEXT NOT NULL,
                    severity TEXT DEFAULT 'normal',
                    detail TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS cognitive_logs (
                    id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL,
                    member_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    question_text TEXT DEFAULT '',
                    topic_key TEXT DEFAULT '',
                    is_sundowning INTEGER DEFAULT 0,
                    detail TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )

    def ensure_demo_seeded(self) -> None:
        """Seed rich multi-month Sharma Family demo rows strictly under family_id='demo_kanuru_family'."""
        fam_id = "demo_kanuru_family"
        now_iso = datetime.now(timezone.utc).isoformat()
        with _LOCK, self._connect() as conn:
            # 1. Seed Demo Medications (only if empty)
            cnt_med = conn.execute("SELECT COUNT(*) FROM medications WHERE family_id = ?", (fam_id,)).fetchone()[0]
            if cnt_med == 0:
                demo_meds = [
                    ("med_demo_lasix", fam_id, "grandparent_savitri", "Lasix 40mg", "Furosemide", "40mg", "1-0-0", '["Morning"]', 3, "home"),
                    ("med_demo_glycomet", fam_id, "grandparent_savitri", "Glycomet 500mg", "Metformin", "500mg", "1-0-1", '["Morning", "Night"]', 11, "home"),
                    ("med_demo_telma", fam_id, "grandparent_savitri", "Telma 40mg", "Telmisartan", "40mg", "1-0-0", '["Morning"]', 2, "home"),
                    ("med_demo_ecosprin", fam_id, "grandparent_savitri", "Ecosprin 75mg", "Aspirin", "75mg", "0-1-0", '["Afternoon"]', 16, "home"),
                ]
                conn.executemany(
                    """INSERT OR IGNORE INTO medications
                       (id, family_id, member_id, brand_name, generic_salt, dosage, schedule_code, slots_json, days_remaining, source, active, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)""",
                    [(*row, now_iso) for row in demo_meds],
                )

            # 2. Seed Multi-Month LabPulse Biomarkers (HbA1c rising 6.7 -> 7.1 -> 7.6%, eGFR 58 -> 52, LDL 132 -> 144)
            cnt_labs = conn.execute("SELECT COUNT(*) FROM lab_results WHERE family_id = ?", (fam_id,)).fetchone()[0]
            if cnt_labs == 0:
                demo_labs = [
                    ("lab_d1", fam_id, "grandparent_savitri", "HbA1c", 6.7, "%", "2026-06-15", "borderline", "Apollo Diagnostics Q2 2026", "Near 6.5% diabetic control target"),
                    ("lab_d2", fam_id, "grandparent_savitri", "HbA1c", 7.1, "%", "2026-09-12", "high", "Apollo Diagnostics Q3 2026", "Mild upward drift (+0.4%)"),
                    ("lab_d3", fam_id, "grandparent_savitri", "HbA1c", 7.6, "%", "2026-12-08", "high", "Vijayawada Lab Report Dec 2026", "Elevated above 7.0% senior target — discuss with physician"),
                    ("lab_d4", fam_id, "grandparent_savitri", "Fasting Glucose", 124.0, "mg/dL", "2026-06-15", "borderline", "Apollo Diagnostics Q2 2026", ""),
                    ("lab_d5", fam_id, "grandparent_savitri", "Fasting Glucose", 148.0, "mg/dL", "2026-12-08", "high", "Vijayawada Lab Report Dec 2026", "Post-festival glycemic climb"),
                    ("lab_d6", fam_id, "grandparent_savitri", "eGFR", 58.0, "mL/min/1.73m2", "2026-06-15", "borderline", "Apollo Diagnostics Q2 2026", "Mild Stage 3a renal watch"),
                    ("lab_d7", fam_id, "grandparent_savitri", "eGFR", 52.0, "mL/min/1.73m2", "2026-12-08", "borderline", "Vijayawada Lab Report Dec 2026", "Requires caution with ARB + loop diuretic duplication"),
                    ("lab_d8", fam_id, "grandparent_savitri", "LDL Cholesterol", 132.0, "mg/dL", "2026-06-15", "high", "Apollo Diagnostics Q2 2026", "Target <100 mg/dL in T2DM"),
                    ("lab_d9", fam_id, "grandparent_savitri", "LDL Cholesterol", 144.0, "mg/dL", "2026-12-08", "high", "Vijayawada Lab Report Dec 2026", ""),
                    ("lab_d10", fam_id, "grandparent_savitri", "Vitamin B12", 218.0, "pg/mL", "2026-12-08", "borderline", "Vijayawada Lab Report Dec 2026", "Metformin long-term B12 watch"),
                ]
                conn.executemany(
                    """INSERT OR IGNORE INTO lab_results
                       (id, family_id, member_id, test_name, value, unit, test_date, status, doc_name, notes)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    demo_labs,
                )

            # 3. Seed Sample KutumbVault Health Policy + Missing-Nominee / 30-Day Expiry Radar items
            cnt_vault = conn.execute("SELECT COUNT(*) FROM vault_items WHERE family_id = ?", (fam_id,)).fetchone()[0]
            if cnt_vault == 0:
                exp_soon = (datetime.now(timezone.utc) + timedelta(days=18)).strftime("%Y-%m-%d")
                exp_car = (datetime.now(timezone.utc) + timedelta(days=25)).strftime("%Y-%m-%d")
                demo_vault = [
                    (
                        "vault_d_health",
                        fam_id,
                        "Health Insurance",
                        "Star Health Senior Citizens Red Carpet Policy",
                        "Star Health & Allied Insurance (MediAssist TPA)",
                        "SH-AP-72904418",
                        exp_soon,
                        "Rahul Sharma (Son)",
                        1000000,
                        "Star_Health_Senior_Policy_Wordings.pdf",
                        "₹10L senior cover; room rent cap 1% SI (₹10,000/day); 24-month specific-disease waiting period (cataract); 30% co-pay on non-network hospitals; TPA ID: MEDI-908412.",
                        now_iso,
                    ),
                    (
                        "vault_d_epfo",
                        fam_id,
                        "Bank & EPFO Nominee",
                        "SBI Kanuru Senior Savings & FD Summary",
                        "State Bank of India (Kanuru Branch)",
                        "SBI-FD-440192",
                        "2027-08-30",
                        "",
                        1500000,
                        "SBI_Kanuru_FD_Summary.pdf",
                        "Senior FD maturing 2027 — Nominee field currently MISSING; update Form DA-1 at branch.",
                        now_iso,
                    ),
                    (
                        "vault_d_vehicle",
                        fam_id,
                        "Vehicle Insurance",
                        "Honda City Comprehensive Motor Policy",
                        "ICICI Lombard",
                        "IL-KA01-881204",
                        exp_car,
                        "Rahul Sharma",
                        850000,
                        "Vehicle_Policy_KA01.pdf",
                        "Comprehensive zero-dep policy expiring within 30 days.",
                        now_iso,
                    ),
                ]
                conn.executemany(
                    """INSERT OR IGNORE INTO vault_items
                       (id, family_id, category, title, provider, policy_number, expiry_date, nominee, coverage_inr, doc_name, summary, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    demo_vault,
                )

            # 4. Seed SmritiGuard Demo Cognitive Logs (1 repeated-question cluster + 1 mild sundowning note)
            cnt_cog = conn.execute("SELECT COUNT(*) FROM cognitive_logs WHERE family_id = ?", (fam_id,)).fetchone()[0]
            if cnt_cog == 0:
                demo_cog = [
                    ("cog_d1", fam_id, "grandparent_savitri", "memory_question", "Who is Rahul and when is he calling today?", "rahul_call_time", 0, "Calmly reassured via [Family Memory Profile] photo card.", now_iso),
                    ("cog_d2", fam_id, "grandparent_savitri", "memory_question", "When will Rahul call me? Did he reach Bengaluru?", "rahul_call_time", 1, "Repeated evening question (6:45 PM sundowning window) — logged for gentle routine anchoring.", now_iso),
                    ("cog_d3", fam_id, "grandparent_savitri", "memory_question", "Where is my evening tea and did Rahul call?", "rahul_call_time", 1, "3rd repetition within 24h — surfaced [Dementia Care Guide] calm validation steps for Lakshmi & Rahul.", now_iso),
                ]
                conn.executemany(
                    """INSERT OR IGNORE INTO cognitive_logs
                       (id, family_id, member_id, event_type, question_text, topic_key, is_sundowning, detail, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    demo_cog,
                )

    # ------------------------------------------------------------------
    # Medications & Dose Adherence
    # ------------------------------------------------------------------
    def list_medications(self, family_id: str, member_id: Optional[str] = None) -> list[dict[str, Any]]:
        with _LOCK, self._connect() as conn:
            if member_id:
                rows = conn.execute(
                    "SELECT * FROM medications WHERE family_id = ? AND member_id = ? AND active = 1 ORDER BY updated_at DESC",
                    (family_id, member_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM medications WHERE family_id = ? AND active = 1 ORDER BY updated_at DESC",
                    (family_id,),
                ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["slots"] = json.loads(d.pop("slots_json", '["Morning"]') or '["Morning"]')
                out.append(d)
            return out

    def upsert_medication(
        self,
        *,
        family_id: str,
        member_id: str,
        brand_name: str,
        generic_salt: str,
        dosage: str = "",
        schedule_code: str = "1-0-0",
        slots: Optional[list[str]] = None,
        days_remaining: int = 15,
        source: str = "prescription",
    ) -> dict[str, Any]:
        med_id = f"med_{uuid.uuid5(uuid.NAMESPACE_DNS, f'{family_id}:{member_id}:{brand_name.lower()}').hex[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        resolved_slots = slots or self._parse_schedule_slots(schedule_code)
        with _LOCK, self._connect() as conn:
            conn.execute(
                """INSERT INTO medications
                   (id, family_id, member_id, brand_name, generic_salt, dosage, schedule_code, slots_json, days_remaining, source, active, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                   ON CONFLICT(id) DO UPDATE SET
                     generic_salt=excluded.generic_salt,
                     dosage=excluded.dosage,
                     schedule_code=excluded.schedule_code,
                     slots_json=excluded.slots_json,
                     days_remaining=excluded.days_remaining,
                     source=excluded.source,
                     active=1,
                     updated_at=excluded.updated_at""",
                (
                    med_id,
                    family_id,
                    member_id,
                    brand_name,
                    generic_salt,
                    dosage,
                    schedule_code,
                    json.dumps(resolved_slots),
                    int(days_remaining),
                    source,
                    now_iso,
                ),
            )
        return {
            "id": med_id,
            "family_id": family_id,
            "member_id": member_id,
            "brand_name": brand_name,
            "generic_salt": generic_salt,
            "dosage": dosage,
            "schedule_code": schedule_code,
            "slots": resolved_slots,
            "days_remaining": int(days_remaining),
            "source": source,
        }

    def deactivate_medication(self, family_id: str, member_id: Optional[str], drug_query: str) -> list[str]:
        """Deactivate any active medication matching brand_name or generic_salt (used by DoctorScribe Stop orders)."""
        q = re.sub(r"[^a-z0-9]+", " ", (drug_query or "").lower()).strip()
        root = q.split()[0] if q else ""
        if not root or len(root) < 3:
            return []
        stopped: list[str] = []
        now_iso = datetime.now(timezone.utc).isoformat()
        with _LOCK, self._connect() as conn:
            if member_id:
                rows = conn.execute(
                    "SELECT id, brand_name, generic_salt FROM medications WHERE family_id = ? AND member_id = ? AND active = 1",
                    (family_id, member_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, brand_name, generic_salt FROM medications WHERE family_id = ? AND active = 1",
                    (family_id,),
                ).fetchall()
            for r in rows:
                b = str(r["brand_name"] or "").lower()
                s = str(r["generic_salt"] or "").lower()
                if root in b or root in s or (q and (q in b or q in s)):
                    conn.execute(
                        "UPDATE medications SET active = 0, updated_at = ? WHERE id = ?",
                        (now_iso, r["id"]),
                    )
                    stopped.append(str(r["brand_name"]))
        return stopped

    @staticmethod
    def _parse_schedule_slots(code: str) -> list[str]:
        low = (code or "").strip().lower()
        if "1-1-1" in low or "tid" in low or "thrice" in low:
            return ["Morning", "Afternoon", "Night"]
        if "1-0-1" in low or "bd" in low or "twice" in low or ("breakfast" in low and "dinner" in low):
            return ["Morning", "Night"]
        if "0-1-0" in low or "lunch" in low or "afternoon" in low:
            return ["Afternoon"]
        if "0-0-1" in low or "hs" in low or "bedtime" in low or "night" in low:
            return ["Night"]
        return ["Morning"]

    def log_dose(
        self,
        *,
        family_id: str,
        member_id: str,
        medication_id: str,
        med_name: str,
        slot: str,
        status: str,
        log_date: Optional[str] = None,
    ) -> dict[str, Any]:
        ist = timezone(timedelta(hours=5, minutes=30))
        today = log_date or datetime.now(ist).strftime("%Y-%m-%d")
        now_iso = datetime.now(timezone.utc).isoformat()
        norm_status = (status or "taken").strip().lower()
        log_id = f"dl_{uuid.uuid5(uuid.NAMESPACE_DNS, f'{family_id}:{medication_id}:{slot}:{today}').hex[:12]}"
        already_logged = False
        with _LOCK, self._connect() as conn:
            prev_row = conn.execute(
                "SELECT status FROM dose_logs WHERE id = ?",
                (log_id,),
            ).fetchone()
            prev_status = str(prev_row["status"]).lower() if prev_row else None

            if prev_status == norm_status and norm_status == "taken":
                already_logged = True
            else:
                conn.execute(
                    """INSERT INTO dose_logs
                       (id, family_id, member_id, medication_id, med_name, slot, log_date, status, logged_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(id) DO UPDATE SET status=excluded.status, logged_at=excluded.logged_at""",
                    (log_id, family_id, member_id, medication_id, med_name, slot, today, norm_status, now_iso),
                )
                if prev_status != "taken" and norm_status == "taken":
                    conn.execute(
                        "UPDATE medications SET days_remaining = MAX(0, days_remaining - 1) WHERE id = ? AND family_id = ?",
                        (medication_id, family_id),
                    )
                elif prev_status == "taken" and norm_status != "taken":
                    conn.execute(
                        "UPDATE medications SET days_remaining = days_remaining + 1 WHERE id = ? AND family_id = ?",
                        (medication_id, family_id),
                    )
        return {
            "id": log_id,
            "family_id": family_id,
            "member_id": member_id,
            "medication_id": medication_id,
            "med_name": med_name,
            "slot": slot,
            "log_date": today,
            "status": norm_status,
            "already_logged": already_logged,
            "logged_at": now_iso,
        }

    def list_dose_logs(self, family_id: str, log_date: Optional[str] = None) -> list[dict[str, Any]]:
        ist = timezone(timedelta(hours=5, minutes=30))
        today = log_date or datetime.now(ist).strftime("%Y-%m-%d")
        with _LOCK, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM dose_logs WHERE family_id = ? AND log_date = ? ORDER BY logged_at DESC",
                (family_id, today),
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # LabPulse Results
    # ------------------------------------------------------------------
    def add_lab_results(self, family_id: str, member_id: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        saved: list[dict[str, Any]] = []
        with _LOCK, self._connect() as conn:
            for row in rows:
                lid = f"lab_{uuid.uuid4().hex[:10]}"
                item = {
                    "id": lid,
                    "family_id": family_id,
                    "member_id": member_id,
                    "test_name": str(row.get("test_name", "Biomarker")).strip(),
                    "value": float(row.get("value", 0.0)),
                    "unit": str(row.get("unit", "")).strip(),
                    "test_date": str(row.get("test_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d"))[:10],
                    "status": str(row.get("status", "normal")).lower(),
                    "doc_name": str(row.get("doc_name", "Uploaded Lab Report")),
                    "notes": str(row.get("notes", "")),
                }
                conn.execute(
                    """INSERT INTO lab_results
                       (id, family_id, member_id, test_name, value, unit, test_date, status, doc_name, notes)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        item["id"], item["family_id"], item["member_id"], item["test_name"],
                        item["value"], item["unit"], item["test_date"], item["status"],
                        item["doc_name"], item["notes"],
                    ),
                )
                saved.append(item)
        return saved

    def list_lab_results(self, family_id: str, member_id: Optional[str] = None) -> list[dict[str, Any]]:
        with _LOCK, self._connect() as conn:
            if member_id and member_id != "all":
                rows = conn.execute(
                    "SELECT * FROM lab_results WHERE family_id = ? AND member_id = ? ORDER BY test_date ASC",
                    (family_id, member_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM lab_results WHERE family_id = ? ORDER BY test_date ASC",
                    (family_id,),
                ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # KutumbVault Items (deduplicates/updates matching policies so nominee updates clear alerts cleanly)
    # ------------------------------------------------------------------
    def add_vault_item(self, family_id: str, item: dict[str, Any]) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        pol_no = str(item.get("policy_number", "")).strip()
        cat = str(item.get("category", "Insurance Policy")).strip()
        title = str(item.get("title", "Family Policy Document")).strip()
        provider = str(item.get("provider", "")).strip()
        expiry = str(item.get("expiry_date", "")).strip()
        nominee = str(item.get("nominee", "")).strip()
        cov_inr = int(float(item.get("coverage_inr", 0) or 0))
        doc_name = str(item.get("doc_name", "")).strip()
        summary = str(item.get("summary", "")).strip()

        with _LOCK, self._connect() as conn:
            existing_rows = conn.execute(
                "SELECT * FROM vault_items WHERE family_id = ? ORDER BY created_at DESC",
                (family_id,),
            ).fetchall()
            match_id: Optional[str] = None
            for row in existing_rows:
                r_pol = str(row["policy_number"] or "").strip()
                r_cat = str(row["category"] or "").strip()
                r_title = str(row["title"] or "").strip().lower()
                r_prov = str(row["provider"] or "").strip().lower()
                r_nom = str(row["nominee"] or "").strip()
                if pol_no and r_pol and pol_no.lower() == r_pol.lower():
                    match_id = str(row["id"])
                    break
                if r_cat.lower() == cat.lower():
                    if (not r_nom and nominee) or (title.lower() == r_title) or (provider and provider.lower() == r_prov):
                        match_id = str(row["id"])
                        break

            if match_id:
                conn.execute(
                    """UPDATE vault_items
                       SET title=?, provider=?, policy_number=?, expiry_date=?, nominee=?,
                           coverage_inr=?, doc_name=?, summary=?, created_at=?
                       WHERE id=? AND family_id=?""",
                    (
                        title,
                        provider,
                        pol_no,
                        expiry,
                        nominee,
                        cov_inr,
                        doc_name,
                        summary,
                        now_iso,
                        match_id,
                        family_id,
                    ),
                )
                vid = match_id
            else:
                vid = f"vault_{uuid.uuid4().hex[:10]}"
                conn.execute(
                    """INSERT INTO vault_items
                       (id, family_id, category, title, provider, policy_number, expiry_date, nominee, coverage_inr, doc_name, summary, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        vid, family_id, cat, title, provider, pol_no, expiry, nominee, cov_inr, doc_name, summary, now_iso
                    ),
                )
        return {
            "id": vid,
            "family_id": family_id,
            "category": cat,
            "title": title,
            "provider": provider,
            "policy_number": pol_no,
            "expiry_date": expiry,
            "nominee": nominee,
            "coverage_inr": cov_inr,
            "doc_name": doc_name,
            "summary": summary,
            "created_at": now_iso,
        }

    def list_vault_items(self, family_id: str) -> list[dict[str, Any]]:
        with _LOCK, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM vault_items WHERE family_id = ? ORDER BY created_at DESC",
                (family_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # SmritiGuard Cognitive Logs
    # ------------------------------------------------------------------
    def add_cognitive_log(
        self,
        *,
        family_id: str,
        member_id: str,
        event_type: str,
        question_text: str,
        topic_key: str,
        is_sundowning: bool = False,
        detail: str = "",
    ) -> dict[str, Any]:
        cid = f"cog_{uuid.uuid4().hex[:10]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        with _LOCK, self._connect() as conn:
            conn.execute(
                """INSERT INTO cognitive_logs
                   (id, family_id, member_id, event_type, question_text, topic_key, is_sundowning, detail, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (cid, family_id, member_id, event_type, question_text, topic_key, 1 if is_sundowning else 0, detail, now_iso),
            )
        return {
            "id": cid,
            "family_id": family_id,
            "member_id": member_id,
            "event_type": event_type,
            "question_text": question_text,
            "topic_key": topic_key,
            "is_sundowning": is_sundowning,
            "detail": detail,
            "created_at": now_iso,
        }

    def list_cognitive_logs(self, family_id: str, member_id: Optional[str] = None) -> list[dict[str, Any]]:
        with _LOCK, self._connect() as conn:
            if member_id and member_id != "all":
                rows = conn.execute(
                    "SELECT * FROM cognitive_logs WHERE family_id = ? AND member_id = ? ORDER BY created_at DESC LIMIT 40",
                    (family_id, member_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM cognitive_logs WHERE family_id = ? ORDER BY created_at DESC LIMIT 40",
                    (family_id,),
                ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["is_sundowning"] = bool(d.get("is_sundowning"))
                out.append(d)
            return out

    # ------------------------------------------------------------------
    # Medical Graph Edges & Document Registry
    # ------------------------------------------------------------------
    def add_medical_edge(
        self,
        *,
        family_id: str,
        source_id: str,
        source_label: str,
        source_type: str,
        relation: str,
        target_id: str,
        target_label: str,
        target_type: str,
        severity: str = "normal",
        detail: str = "",
    ) -> None:
        eid = f"e_{uuid.uuid5(uuid.NAMESPACE_DNS, f'{family_id}:{source_id}:{relation}:{target_id}').hex[:12]}"
        with _LOCK, self._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO medical_graph_edges
                   (id, family_id, source_id, source_label, source_type, relation, target_id, target_label, target_type, severity, detail)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (eid, family_id, source_id, source_label, source_type, relation, target_id, target_label, target_type, severity, detail),
            )

    def list_medical_edges(self, family_id: str) -> list[dict[str, Any]]:
        with _LOCK, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM medical_graph_edges WHERE family_id = ?",
                (family_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def record_document(
        self,
        *,
        family_id: str,
        member_id: str,
        doc_name: str,
        corpus_type: str,
        pii_scrubbed: int,
        chunks_count: int,
        effective_date: str = "",
    ) -> str:
        did = f"doc_{uuid.uuid4().hex[:10]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        with _LOCK, self._connect() as conn:
            conn.execute(
                """INSERT INTO documents
                   (id, family_id, member_id, doc_name, corpus_type, pii_scrubbed, chunks_count, effective_date, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (did, family_id, member_id, doc_name, corpus_type, pii_scrubbed, chunks_count, effective_date, now_iso),
            )
        return did


sqlite_store = KutumbSQLiteStore()
