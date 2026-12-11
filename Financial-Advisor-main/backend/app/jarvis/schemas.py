"""Strict Pydantic schemas & event contracts for JARVIS Financial OS."""
from datetime import datetime
from enum import Enum
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class DialogueDecisionType(str, Enum):
    GREETING = "GREETING"
    SMALL_TALK = "SMALL_TALK"
    GENERAL_QUESTION = "GENERAL_QUESTION"
    FINANCIAL_ADVICE = "FINANCIAL_ADVICE"
    EXPLAIN_SCREEN = "EXPLAIN_SCREEN"
    CLARIFICATION = "CLARIFICATION"
    TASK_REQUEST = "TASK_REQUEST"
    FOLLOW_UP = "FOLLOW_UP"
    CORRECTION = "CORRECTION"
    APPROVAL_DISCUSSION = "APPROVAL_DISCUSSION"
    CANCEL = "CANCEL"
    SLEEP = "SLEEP"
    HELP = "HELP"
    UNSUPPORTED = "UNSUPPORTED"


class RiskClass(str, Enum):
    UI_ONLY = "UI_ONLY"
    READ = "READ"
    ROUTINE_MUTATION = "ROUTINE_MUTATION"
    SENSITIVE_MUTATION = "SENSITIVE_MUTATION"
    CRITICAL = "CRITICAL"
    PROHIBITED = "PROHIBITED"


class ExecutionPolicy(str, Enum):
    AUTO = "AUTO"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    DENIED = "DENIED"


class CapabilityStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    UNCONFIGURED = "UNCONFIGURED"
    NOT_AUTHORIZED = "NOT_AUTHORIZED"
    OFFLINE = "OFFLINE"
    UNSUPPORTED = "UNSUPPORTED"


class DateRangeContext(BaseModel):
    model_config = ConfigDict(extra="ignore")
    start_date: Optional[str] = Field(default=None, max_length=40)
    end_date: Optional[str] = Field(default=None, max_length=40)
    label: Optional[str] = Field(default=None, max_length=60)


class FrontendContextEnvelope(BaseModel):
    model_config = ConfigDict(extra="ignore")
    version: int = Field(default=1, ge=1, le=5)
    page_key: str = Field(default="unknown", max_length=80)
    current_path: str = Field(default="/individual/dashboard", max_length=200)
    active_org_id: Optional[str] = Field(default=None, max_length=64)
    selected_record_id: Optional[str] = Field(default=None, max_length=64)
    selected_record_type: Optional[str] = Field(default=None, max_length=40)
    date_range: Optional[DateRangeContext] = None
    filters: dict[str, Any] = Field(default_factory=dict)
    chart_id: Optional[str] = Field(default=None, max_length=80)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    selected_values: dict[str, Any] = Field(default_factory=dict)


class CommandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(..., min_length=1, max_length=2000)
    thread_id: Optional[str] = Field(default=None, max_length=64)
    idempotency_key: Optional[str] = Field(default=None, max_length=128)
    input_mode: Literal["text", "voice", "clap_voice", "wake_word", "alert"] = "text"
    frontend_context: FrontendContextEnvelope = Field(default_factory=FrontendContextEnvelope)
    voice_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class ApprovalDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVE", "REJECT"]
    note: Optional[str] = Field(default=None, max_length=400)
    edited_arguments: Optional[dict[str, Any]] = None
    expected_version: Optional[int] = Field(default=None, ge=1)
    expected_digest: Optional[str] = Field(default=None, max_length=128)


class UIReceiptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action_id: str = Field(..., min_length=1, max_length=80)
    tool: str = Field(..., min_length=1, max_length=80)
    status: Literal["QUEUED", "DISPATCHED", "SUCCEEDED", "FAILED", "UNSUPPORTED", "CANCELLED"]
    detail: Optional[str] = Field(default=None, max_length=400)
    verified_state: dict[str, Any] = Field(default_factory=dict)


class ThreadCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(default="New JARVIS Session", min_length=1, max_length=120)


class PreferencesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    voice_enabled: bool = False
    tts_enabled: bool = False
    clap_wake_enabled: bool = False
    wake_word_enabled: bool = False
    wake_word: str = Field(default="hey jarvis", min_length=2, max_length=40)
    sensitivity: float = Field(default=0.65, ge=0.1, le=1.0)
    min_clap_interval_ms: int = Field(default=150, ge=80, le=500)
    max_clap_interval_ms: int = Field(default=700, ge=300, le=1500)
    cooldown_ms: int = Field(default=2000, ge=500, le=10000)
    quiet_mode: bool = False
    speaking_rate: float = Field(default=1.05, ge=0.5, le=2.0)
    verbosity: Literal["CONCISE", "BALANCED", "DETAILED"] = "BALANCED"
    language: str = Field(default="en-IN", max_length=20)
    realtime_voice_provider: Literal["browser", "gemini", "openai_realtime", "disabled"] = "browser"
    consent_mic_background: bool = False
    preferred_date_range: str = Field(default="this_month", max_length=40)
    preferred_report_format: Literal["csv", "pdf", "excel"] = "pdf"
    preferred_name: Optional[str] = Field(default=None, max_length=60)
    tone_style: Literal["WARM", "FORMAL", "DIRECT"] = "WARM"
    inactivity_timeout_sec: int = Field(default=45, ge=15, le=180)
    clap_echo_cancellation: bool = False
    clap_auto_gain: bool = False
    clap_noise_suppression: bool = False
    preferred_mic_device_id: Optional[str] = Field(default=None, max_length=128)


class AlertRuleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=2, max_length=120)
    condition_type: Literal[
        "LOW_CASH_RUNWAY",
        "BUDGET_UTILIZATION",
        "EXPENSE_ANOMALY",
        "INVOICE_DELAY_RISK",
        "SUBSCRIPTION_DUE",
        "GOAL_FEASIBILITY",
        "ML_DRIFT",
    ]
    threshold: float = Field(..., ge=0.0, le=100_000_000.0)
    org_id: Optional[str] = Field(default=None, max_length=64)
    evaluation_interval_minutes: int = Field(default=60, ge=15, le=1440)
    quiet_hours_start: int = Field(default=22, ge=0, le=23)
    quiet_hours_end: int = Field(default=7, ge=0, le=23)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    cooldown_minutes: int = Field(default=240, ge=15, le=10080)
    channel: Literal["in_app", "voice_if_active"] = "in_app"
    enabled: bool = True


class AlertPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: Optional[bool] = None
    threshold: Optional[float] = Field(default=None, ge=0.0, le=100_000_000.0)
    evaluation_interval_minutes: Optional[int] = Field(default=None, ge=15, le=1440)
    snooze_minutes: Optional[int] = Field(default=None, ge=5, le=10080)


class DevicePairCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pairing_code: str = Field(..., min_length=6, max_length=32)
    device_name: str = Field(..., min_length=2, max_length=80)
    platform: Literal["windows", "macos", "linux"] = "windows"
    allowed_capabilities: list[str] = Field(default_factory=lambda: ["desktop.open_app", "desktop.system_stats"])


class DesktopCommandResultRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str = Field(..., min_length=1, max_length=64)
    step_id: str = Field(..., min_length=1, max_length=32)
    status: Literal["SUCCEEDED", "FAILED"]
    output: dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = Field(default=None, max_length=400)


class DesktopJobResultRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["SUCCEEDED", "FAILED"]
    output: dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = Field(default=None, max_length=400)


class PlannedStep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step_id: str = Field(..., min_length=1, max_length=32)
    tool: str = Field(..., min_length=1, max_length=80)
    arguments: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)
    rationale: str = Field(default="", max_length=300)


class ExecutionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_version: int = 1
    intent: str = Field(..., min_length=1, max_length=80)
    dialogue_mode: DialogueDecisionType = DialogueDecisionType.TASK_REQUEST
    direct_response: Optional[str] = Field(default=None, max_length=1600)
    spoken_response: Optional[str] = Field(default=None, max_length=400)
    expecting_follow_up: bool = True
    clarification_needed: bool = False
    clarification_question: Optional[str] = Field(default=None, max_length=400)
    steps: list[PlannedStep] = Field(default_factory=list, max_length=12)
    planner_source: str = "deterministic"


class ToolSpec(BaseModel):
    name: str
    version: str = "1.0.0"
    category: str
    description: str
    examples: list[str] = Field(default_factory=list)
    risk_class: RiskClass
    default_policy: ExecutionPolicy
    required_account_types: list[str] = Field(default_factory=lambda: ["INDIVIDUAL", "BUSINESS"])
    required_org_permission: Optional[str] = None
    requires_org: bool = False
    requires_frontend_ack: bool = False
    requires_device: bool = False
    idempotent: bool = True
    input_schema: dict[str, Any] = Field(default_factory=dict)
    capability_status: CapabilityStatus = CapabilityStatus.AVAILABLE
    unavailable_reason: Optional[str] = None
