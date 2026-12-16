from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class Severity(str, Enum):
    GREEN = "GREEN"
    AMBER = "AMBER"
    RED = "RED"
    INFO = "INFO"


class TriageLevel(str, Enum):
    GREEN = "GREEN"
    AMBER = "AMBER"
    RED = "RED"


class AgentEvent(BaseModel):
    id: str
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    agent_name: str
    tool_used: str
    status: str = "completed"  # running | completed | alert | fallback | error
    detail: str
    severity: Severity = Severity.INFO
    node_ids: list[str] = Field(default_factory=list)
    domino_id: Optional[str] = None
    family_id: Optional[str] = None
    target_agent: Optional[str] = None
    trace_id: str = ""
    latency_ms: float = 0.0
    model_tier: str = "deterministic"
    metadata: dict[str, Any] = Field(default_factory=dict)


class WordTimestamp(BaseModel):
    word: str
    start: float
    end: float


class SpeechMetrics(BaseModel):
    pause_to_speech_ratio: float
    mean_pre_noun_latency: float
    mattr: float
    pronoun_to_noun_ratio: float
    rqa_recurrence_rate: float
    speaking_duration_sec: float
    total_duration_sec: float
    word_count: int
    words_per_minute: float = 0.0


class CognitiveAssessment(BaseModel):
    session_id: str
    month: int
    date: str
    title: str
    language: str = "en-IN"
    transcript: str
    metrics: SpeechMetrics
    z_scores: dict[str, float]
    z_composite: float
    acute_cliff_triggered: bool = False
    contradictions: list[dict[str, Any]] = Field(default_factory=list)
    verbatim_repeats: list[dict[str, Any]] = Field(default_factory=list)
    triage: TriageLevel = TriageLevel.GREEN
    clinical_status_label: str = "Speech Cadence Stable (Within Personal Baseline)"
    disclaimer: str = (
        "Non-Diagnostic Longitudinal Screening Support — Share with Qualified Physician."
    )


class StorybookPanel(BaseModel):
    panel_index: int
    caption: str
    image_url: str
    prompt: str = ""


class Storybook(BaseModel):
    id: str
    story_session_id: str
    title: str
    date: str
    language: str = "en-IN"
    narration_text: str
    audio_url: Optional[str] = None
    recorded_audio_url: Optional[str] = None
    has_real_voice: bool = False
    audio_duration_sec: Optional[float] = None
    movie_url: Optional[str] = None
    movie_mode: str = "hybrid"
    movie_duration_sec: Optional[float] = None
    panels: list[StorybookPanel] = Field(default_factory=list)
    created_for: str = "Aarav"
    narrated_by: str = "Savitri Devi (Amma)"


class MedicationItem(BaseModel):
    brand_name: str
    generic_salt: str
    dosage_mg: str
    frequency: str
    timing: str = "Morning"
    source: str = "home"  # home | discharge


class RedactionResult(BaseModel):
    original_preview: str
    redacted_text: str
    entities_masked: list[dict[str, Any]]
    token_map: dict[str, str]
    before_image_b64: Optional[str] = None
    after_image_b64: Optional[str] = None
    pii_status: str = ""


class DischargeAuditResult(BaseModel):
    redaction: RedactionResult
    extracted_medications: list[MedicationItem]
    duplicate_salts: list[dict[str, Any]]
    interactions: list[dict[str, Any]]
    vernacular_schedule: dict[str, list[dict[str, str]]]
    triage: TriageLevel
    summary: str


class ScamAnalysisResult(BaseModel):
    synthetic_voice_probability: float
    social_engineering_score: float
    combined_risk: float
    is_scam_blocked: bool
    acoustic_features: dict[str, float]
    detected_tactics: list[str]
    transcript: str
    audio_url: Optional[str] = None
    triage: TriageLevel


class VisionEventRequest(BaseModel):
    mode: str = "fall_watch"  # fall_watch | posture
    event_type: str = "possible_fall"  # possible_fall | posture_rep | posture_correction | heartbeat
    torso_angle_deg: float = 0.0
    bbox_aspect_ratio: float = 0.5
    hip_velocity: float = 0.0
    stillness_sec: float = 0.0
    rep_count: int = 0
    posture_feedback: str = ""
    simulated: bool = False


class WelfareResponseRequest(BaseModel):
    alert_id: Optional[str] = None
    responded_ok: bool = True
    transcript: str = "Yes, I am okay"


class AlertItem(BaseModel):
    id: str
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    agent_name: str
    severity: TriageLevel
    title: str
    detail: str
    suppressed_in_focus: bool = False
    acknowledged: bool = False
    action_url: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TriageState(BaseModel):
    level: TriageLevel = TriageLevel.GREEN
    compound_risk_score: float = 0.08
    focus_mode: bool = True
    engineer_status: str = "Production On-Call / Focus Mode"
    active_signals: list[dict[str, Any]] = Field(default_factory=list)
    headline: str = "All family systems nominal. Zero interruptions needed."
    suppressed_amber_count: int = 0
    active_red_count: int = 0


class AmmaPhoneState(BaseModel):
    ringing: bool = False
    active_call: bool = False
    language: str = "en-IN"
    caller_label: str = "KathaPulse Daily Companion"
    current_prompt: str = "Good evening Amma! Aarav wants to hear one of your childhood stories tonight."
    subtitles: dict[str, str] = Field(default_factory=dict)
    audio_url: Optional[str] = None
    scam_blocked: bool = False
    scam_banner_text: str = ""
    welfare_check_active: bool = False
    welfare_countdown_sec: int = 10
    welfare_alert_id: Optional[str] = None
    reminders: list[dict[str, str]] = Field(default_factory=list)
