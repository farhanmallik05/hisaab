from datetime import date as DateType, datetime
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class Status(str, Enum):
    NEW = "NEW"
    NEEDS_INFO = "NEEDS_INFO"
    HELD = "HELD"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    EXPLAINED = "EXPLAINED"
    PAID = "PAID"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


class Candidate(BaseModel):
    id: str
    label: str
    dense: float
    rerank: float | None = None


class Match(BaseModel):
    kind: Literal["variety", "farmer"]
    chosen_id: str | None
    confidence: float | None
    method: Literal["phone", "dense", "dense+rerank", "none"]
    outcome: Literal["accepted", "ambiguous", "no_match"]
    candidates: list[Candidate] = Field(default_factory=list)


class SlipFields(BaseModel):
    slip_no: str | None = None
    date: DateType | None = None
    vehicle_no: str | None = None
    commodity_text: str | None = None
    gross_kg: int | None = None
    tare_kg: int | None = None
    net_kg: int | None = None
    moisture_pct: Decimal | None = None
    raw_markdown: str = ""


class VoiceFacts(BaseModel):
    transcript: str
    source: Literal["voice", "text"]
    detected_lang: Literal["hi", "en"] = "hi"
    intent: Literal["submit_lot", "settlement_query", "dispute_deduction", "advance_request", "other"]
    qty_qtl_claimed: Decimal | None = None
    advance_claimed: Decimal | None = None
    variety_mention: str | None = None
    farmer_mention: str | None = None


class Check(BaseModel):
    id: str
    ok: bool
    detail: str


class RuleLine(BaseModel):
    rule_id: str
    label_en: str
    label_hi: str
    basis: str
    amount: Decimal
    sign: Literal["+", "-", "info"]


class Settlement(BaseModel):
    rate_row_id: str
    rate_per_qtl: Decimal
    net_qtl: Decimal
    gross_value: Decimal
    lines: list[RuleLine]
    net_payable: Decimal


class Decision(BaseModel):
    action: Literal["DRAFT_SETTLEMENT", "ASK", "HOLD", "EXPLAIN"]
    message_kind: str
    reasons: list[str] = Field(default_factory=list)
    rules_fired: list[str] = Field(default_factory=list)


class GuardResult(BaseModel):
    model: str
    verdict: Literal["Safe", "Unsafe", "Controversial", "Unparsed"]
    allow: bool
    raw: str = ""


class Message(BaseModel):
    to: Literal["farmer", "munim"]
    lang: Literal["hi", "en"]
    kind: str
    text: str
    requires_approval: bool
    number_check_ok: bool
    guard: GuardResult | None = None
    state: Literal["queued", "sent", "blocked"]
    external_msg_id: str | None = None
    delivery_mode: Literal["simulated", "live", "none"] = "none"
    delivery_status: Literal["pending", "sent", "delivered", "read", "failed", "blocked_unapproved"] = "pending"
    template_name: str | None = None
    template_status: Literal["APPROVED", "PENDING", "REJECTED", "FREEFORM_WINDOW"] | None = None
    delivery_error: str | None = None
    sms_fallback_text: str | None = None


class ManualOverride(BaseModel):
    net_kg: int | None = None
    gross_kg: int | None = None
    tare_kg: int | None = None
    commodity_text: str | None = None
    variety_code: str | None = None
    moisture_pct: Decimal | None = None
    farmer_id: str | None = None
    partial_recovery_inr: Decimal | None = None
    note: str = ""
    resolved_by: str
    source: Literal["farmer_reply", "munim_override"] = "munim_override"
    resolved_at: datetime


class ApprovalRecord(BaseModel):
    decision: Literal["approve", "reject"]
    decided_by: str
    note: str = ""
    tx_id: str | None = None
    ts: datetime


class CaseOutput(BaseModel):
    case_id: str
    status: Status
    sender_phone: str
    rules_version: str
    slip_image_url: str | None = None
    voice: VoiceFacts | None = None
    slip: SlipFields | None = None
    resolved_overrides: ManualOverride | None = None
    farmer: Match | None = None
    variety: Match | None = None
    checks: list[Check] = Field(default_factory=list)
    decision: Decision | None = None
    settlement: Settlement | None = None
    messages: list[Message] = Field(default_factory=list)
    approval: ApprovalRecord | None = None
