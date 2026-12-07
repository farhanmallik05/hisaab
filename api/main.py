from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import anyio
import httpx
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel


def _load_dotenv_if_not_testing() -> None:
    if os.getenv("PYTEST_CURRENT_TEST"):
        return
    env_path = Path(".env")
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


_load_dotenv_if_not_testing()

from engine.backup_genai import active_backup_label
from engine.decide import build_advance_issued_message, build_paid_message, effective_slip, get_settle_date
from engine.graph import process_case, reply_to_case, resolve_case
from engine.guard import check_guard
from engine.match import load_aliases
from engine.messages import extract_settlement_number_sets, number_check, numbers_in, render_message
from engine.payments import pay, reset_payments
from engine.rates import ensure_default_rate_pdf
from engine.rules import compute_settlement, load_apmc_presets, load_open_advances, load_rules
from engine.schemas import CaseOutput, Check, Decision, Message, Status, VoiceFacts
from engine.store import ConflictError, NotFoundError, Store, create_store
from engine.voice import classify_intent
from engine.whatsapp import (
    WhatsAppAuthError,
    WhatsAppConfigError,
    dispatch_outbound_messages,
    parse_whatsapp_webhook,
    resolve_media_bytes,
    verify_whatsapp_signature,
)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_SLIP_EXTS = {".jpg", ".jpeg", ".png"}
ALLOWED_VOICE_EXTS = {".ogg", ".wav"}
ALLOWED_SLIP_MIMES = {"image/jpeg", "image/jpg", "image/png", "application/octet-stream"}
ALLOWED_VOICE_MIMES = {"audio/ogg", "audio/opus", "audio/wav", "audio/x-wav", "application/octet-stream"}

_STORES: dict[str, Store] = {}
_STORE_LOCK = threading.Lock()
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_RATE_LOCK = threading.Lock()

_CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if o.strip()
]

app = FastAPI(title="Hisaab Mandi Settlement API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


_PURE_NUMERIC_REPLY_RE = re.compile(
    r"^[\d०-९.,\s]+(?:kg|kgs|qtl|quintal|किलो|किग्रा|क्विंटल)?$", re.I
)


def _should_auto_reply(pending: CaseOutput | None, text: str) -> bool:
    if pending is None or not text.strip():
        return False
    if _PURE_NUMERIC_REPLY_RE.match(text.strip()):
        return True
    intent, _ = classify_intent(text)
    return intent not in {"dispute_deduction", "settlement_query", "advance_request"}


def _default_db_path() -> str:
    return "/tmp/hisaab.db" if os.getenv("VERCEL") == "1" else "data/hisaab.db"


def _default_uploads_dir() -> str:
    return "/tmp/uploads" if os.getenv("VERCEL") == "1" else "data/uploads"


def get_store() -> Store:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url.startswith(("postgres://", "postgresql://")):
        with _STORE_LOCK:
            store = _STORES.get(database_url)
            if store is None:
                store = create_store(database_url=database_url)
                _STORES[database_url] = store
            return store

    db_path = str(Path(os.getenv("DB_PATH", _default_db_path())).resolve())
    with _STORE_LOCK:
        store = _STORES.get(db_path)
        if store is None or not Path(db_path).exists():
            store = create_store(db_path=db_path)
            _STORES[db_path] = store
        return store


def get_uploads_dir() -> Path:
    d = Path(os.getenv("UPLOADS_DIR", _default_uploads_dir()))
    d.mkdir(parents=True, exist_ok=True)
    return d


def require_munim_auth(authorization: str | None = Header(default=None)) -> str:
    demo_mode = os.getenv("DEMO_MODE", "0") == "1"
    expected = os.getenv("MUNIM_API_TOKEN", "dev-munim-secret" if demo_mode else "")
    if not expected or (not demo_mode and expected == "dev-munim-secret"):
        raise HTTPException(
            status_code=503,
            detail="MUNIM_API_TOKEN must be configured to a non-default secret when DEMO_MODE!=1",
        )
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Invalid Bearer token")
    return token


def _enforce_intake_rate_limit(key: str) -> None:
    rpm = int(os.getenv("RATE_LIMIT_RPM", "120"))
    if rpm <= 0:
        return
    now = time.monotonic()
    cutoff = now - 60.0
    with _RATE_LOCK:
        q = _RATE_BUCKETS[key]
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= rpm:
            raise HTTPException(status_code=429, detail="Rate limit exceeded for intake endpoint")
        q.append(now)


def _verify_intake_hmac(
    raw_payload: bytes,
    signature_header: str | None,
    *,
    body_hash_header: str | None = None,
    slip_bytes: bytes | None = None,
    voice_bytes: bytes | None = None,
) -> None:
    secret = os.getenv("INTAKE_HMAC_SECRET", "").strip()
    if not secret:
        return
    if not signature_header or not signature_header.startswith("sha256="):
        raise HTTPException(status_code=401, detail="Missing webhook signature")

    if body_hash_header:
        slip_sha = hashlib.sha256(slip_bytes or b"").hexdigest()
        voice_sha = hashlib.sha256(voice_bytes or b"").hexdigest()
        expected_digest = hashlib.sha256(
            raw_payload + f"|{slip_sha}|{voice_sha}".encode("utf-8")
        ).hexdigest()
        if not hmac.compare_digest(body_hash_header.strip(), expected_digest):
            raise HTTPException(status_code=401, detail="Payload integrity hash mismatch")
        mac_input = f"{raw_payload.decode('utf-8', errors='replace')}|{expected_digest}".encode("utf-8")
    else:
        mac_input = raw_payload

    expected = "sha256=" + hmac.new(secret.encode("utf-8"), mac_input, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature_header.strip(), expected):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")


def _queue_sie_degraded_case(
    *,
    case_id: str,
    sender_phone: str,
    text: str | None,
    slip_image_url: str | None,
    reason: str,
    store: Store,
) -> CaseOutput:
    """Fail closed to NEEDS_INFO queue when SIE cache misses or upstream inference times out."""
    rules = load_rules()
    case = CaseOutput(
        case_id=case_id,
        status=Status.NEEDS_INFO,
        sender_phone=sender_phone,
        rules_version=rules.version,
        slip_image_url=slip_image_url,
        voice=VoiceFacts(transcript=(text or "").strip(), source="text", detected_lang="hi", intent="other"),
        checks=[Check(id="CHK_SIE_DEGRADED", ok=False, detail=reason[:240])],
        decision=Decision(
            action="ASK",
            message_kind="ASK_SLIP",
            reasons=["SIE_DEGRADED_QUEUE"],
            rules_fired=["SIE_DEGRADED_QUEUE"],
        ),
        messages=[
            Message(
                to="munim",
                lang="en",
                kind="MUNIM_FLAG",
                text=f"Case {case_id} queued safely for manual review (SIE unavailable: {reason[:120]})",
                requires_approval=True,
                number_check_ok=True,
                state="queued",
            )
        ],
    )
    store.save_case(case)
    store.append_event(case_id, "intake", "SIE_DEGRADED_FALLBACK", {"reason": reason[:240]})
    return case


class ApprovalRequest(BaseModel):
    decided_by: str = "munim-1"
    note: str = ""


class ResolveRequest(BaseModel):
    decided_by: str = "munim-1"
    note: str = ""
    net_kg: int | None = None
    variety_code: str | None = None
    moisture_pct: Decimal | None = None
    farmer_id: str | None = None
    partial_recovery_inr: Decimal | None = None


class CaseDetailResponse(BaseModel):
    case: CaseOutput
    events: list[dict[str, Any]]


class IssueAdvanceRequest(BaseModel):
    amount_inr: Decimal
    decided_by: str = "munim-1"
    note: str = ""


class IssueAdvanceResponse(BaseModel):
    advance_id: str
    farmer_id: str
    amount_inr: Decimal
    date: str
    case: CaseOutput


class TemplateStatusRequest(BaseModel):
    approval_status: Literal["APPROVED", "PENDING", "REJECTED"]
    reason: str = ""


class WhatsAppSimulateRequest(BaseModel):
    from_phone: str
    text: str | None = None
    fixture_id: str | None = None
    message_id: str | None = None


@app.get("/health")
def health(deep: bool = False) -> dict[str, Any]:
    rules = load_rules()
    payload: dict[str, Any] = {
        "status": "ok",
        "rules_version": rules.version,
        "cache_only": os.getenv("SIE_CACHE_ONLY", "0") == "1",
        "backup_provider": active_backup_label(),
    }
    if deep:
        db_ok = get_store().ping()
        rate_pdf_ok = ensure_default_rate_pdf().exists()
        uploads_ok = get_uploads_dir().is_dir()
        payload["checks"] = {"db": db_ok, "rate_pdf": rate_pdf_ok, "uploads_dir": uploads_ok}
        if not (db_ok and rate_pdf_ok and uploads_ok):
            raise HTTPException(status_code=503, detail=payload)
    return payload


async def _read_validated_upload(
    upload: UploadFile, allowed_exts: set[str], allowed_mimes: set[str], kind: str
) -> tuple[bytes, str]:
    filename = Path(upload.filename or f"upload{next(iter(allowed_exts))}").name
    ext = Path(filename).suffix.lower()
    if ext not in allowed_exts:
        raise HTTPException(status_code=400, detail=f"Invalid {kind} extension '{ext}'; allowed: {sorted(allowed_exts)}")
    ctype = (upload.content_type or "application/octet-stream").split(";")[0].strip().lower()
    if ctype not in allowed_mimes:
        raise HTTPException(status_code=400, detail=f"Invalid {kind} MIME type '{ctype}'")
    data = await upload.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"{kind} exceeds 10 MB limit")
    return data, ext


@app.post("/cases", response_model=CaseOutput)
async def create_case(
    request: Request,
    sender_phone: str = Form(...),
    text: str | None = Form(default=None),
    received_at: str | None = Form(default=None),
    reply_to_case_id: str | None = Form(default=None),
    slip: UploadFile | None = File(default=None),
    voice: UploadFile | None = File(default=None),
    x_hub_signature_256: str | None = Header(default=None),
    x_hisaab_body_hash: str | None = Header(default=None),
) -> CaseOutput:
    client_host = request.client.host if request.client else "unknown"
    _enforce_intake_rate_limit(f"{client_host}:{sender_phone}")

    case_id = reply_to_case_id or f"CASE-{secrets.token_hex(4).upper()}"
    uploads_dir = get_uploads_dir()

    slip_bytes: bytes | None = None
    slip_ext_clean: str | None = None
    slip_image_url: str | None = None
    if slip is not None:
        slip_bytes, ext = await _read_validated_upload(slip, ALLOWED_SLIP_EXTS, ALLOWED_SLIP_MIMES, "slip")
        slip_ext_clean = "png" if ext == ".png" else "jpeg"
        saved_name = f"{case_id}_slip{ext}"
        (uploads_dir / saved_name).write_bytes(slip_bytes)
        slip_image_url = f"/uploads/{saved_name}"

    voice_bytes: bytes | None = None
    voice_ext_clean: str | None = None
    if voice is not None:
        voice_bytes, v_ext = await _read_validated_upload(voice, ALLOWED_VOICE_EXTS, ALLOWED_VOICE_MIMES, "voice")
        voice_ext_clean = v_ext.lstrip(".")
        saved_vname = f"{case_id}_voice{v_ext}"
        (uploads_dir / saved_vname).write_bytes(voice_bytes)

    _verify_intake_hmac(
        f"{sender_phone}|{text or ''}".encode("utf-8"),
        x_hub_signature_256,
        body_hash_header=x_hisaab_body_hash,
        slip_bytes=slip_bytes,
        voice_bytes=voice_bytes,
    )

    store = get_store()

    def _run_intake() -> CaseOutput:
        try:
            if reply_to_case_id:
                out = reply_to_case(
                    case_id=reply_to_case_id,
                    store=store,
                    text=text,
                    slip_bytes=slip_bytes,
                    slip_ext=slip_ext_clean,
                    slip_image_url=slip_image_url,
                    voice_bytes=voice_bytes,
                    voice_ext=voice_ext_clean,
                    received_at=received_at,
                )
                return dispatch_outbound_messages(out, store)
            # Auto-continue open NEEDS_INFO thread when farmer sends a short text clarification
            if slip_bytes is None and voice_bytes is None and text and text.strip():
                pending_info = store.find_latest_needs_info_case(sender_phone)
                if _should_auto_reply(pending_info, text) and pending_info is not None:
                    out = reply_to_case(
                        case_id=pending_info.case_id,
                        store=store,
                        text=text,
                        received_at=received_at,
                    )
                    return dispatch_outbound_messages(out, store)
            out = process_case(
                case_id=case_id,
                sender_phone=sender_phone,
                text=text,
                slip_bytes=slip_bytes,
                slip_ext=slip_ext_clean,
                slip_image_url=slip_image_url,
                voice_bytes=voice_bytes,
                voice_ext=voice_ext_clean,
                received_at=received_at,
                store=store,
            )
            return dispatch_outbound_messages(out, store)
        except (RuntimeError, httpx.HTTPError, TimeoutError) as exc:
            if isinstance(exc, RuntimeError) and "Cache miss" not in str(exc):
                raise
            return _queue_sie_degraded_case(
                case_id=case_id,
                sender_phone=sender_phone,
                text=text,
                slip_image_url=slip_image_url,
                reason=str(exc),
                store=store,
            )

    try:
        return await anyio.to_thread.run_sync(_run_intake)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Target case not found")
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/cases/{case_id}/reply", response_model=CaseOutput)
async def reply_case_endpoint(
    case_id: str,
    request: Request,
    text: str | None = Form(default=None),
    sender_phone: str | None = Form(default=None),
    received_at: str | None = Form(default=None),
    slip: UploadFile | None = File(default=None),
    voice: UploadFile | None = File(default=None),
    authorization: str | None = Header(default=None),
    x_hub_signature_256: str | None = Header(default=None),
) -> CaseOutput:
    client_host = request.client.host if request.client else "unknown"
    _enforce_intake_rate_limit(f"{client_host}:reply:{case_id}")
    if not (authorization and authorization.startswith("Bearer ")):
        _verify_intake_hmac(f"{case_id}|{text or ''}".encode("utf-8"), x_hub_signature_256)
    else:
        require_munim_auth(authorization)

    store = get_store()
    existing = store.get_case(case_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Case not found")
    if sender_phone:
        req_digits = store._phone_digits(sender_phone)
        case_digits = store._phone_digits(existing.sender_phone)
        if req_digits != case_digits:
            raise HTTPException(status_code=403, detail="sender_phone does not match case owner")

    uploads_dir = get_uploads_dir()
    slip_bytes: bytes | None = None
    slip_ext_clean: str | None = None
    slip_image_url: str | None = None
    if slip is not None:
        slip_bytes, ext = await _read_validated_upload(slip, ALLOWED_SLIP_EXTS, ALLOWED_SLIP_MIMES, "slip")
        slip_ext_clean = "png" if ext == ".png" else "jpeg"
        saved_name = f"{case_id}_reply_slip{ext}"
        (uploads_dir / saved_name).write_bytes(slip_bytes)
        slip_image_url = f"/uploads/{saved_name}"

    voice_bytes: bytes | None = None
    voice_ext_clean: str | None = None
    if voice is not None:
        voice_bytes, v_ext = await _read_validated_upload(voice, ALLOWED_VOICE_EXTS, ALLOWED_VOICE_MIMES, "voice")
        voice_ext_clean = v_ext.lstrip(".")

    def _run_reply() -> CaseOutput:
        out = reply_to_case(
            case_id=case_id,
            store=store,
            text=text,
            slip_bytes=slip_bytes,
            slip_ext=slip_ext_clean,
            slip_image_url=slip_image_url,
            voice_bytes=voice_bytes,
            voice_ext=voice_ext_clean,
            received_at=received_at,
        )
        return dispatch_outbound_messages(out, store)

    try:
        return await anyio.to_thread.run_sync(_run_reply)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Case not found")
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.get("/varieties")
def list_varieties(_tok: str = Depends(require_munim_auth)) -> list[dict[str, str]]:
    aliases = load_aliases()
    return [
        {"code": code, "label": f"{v['variety_en']} ({v['grade']})", "label_hi": v["variety_hi"]}
        for code, v in aliases.items()
    ]


@app.get("/cases", response_model=list[CaseOutput])
def list_cases(
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
    _tok: str = Depends(require_munim_auth),
) -> list[CaseOutput]:
    return get_store().list_cases(status=status, limit=min(max(1, limit), 500), offset=max(0, offset))


@app.get("/cases/{case_id}", response_model=CaseDetailResponse)
def get_case(case_id: str, _tok: str = Depends(require_munim_auth)) -> CaseDetailResponse:
    store = get_store()
    case = store.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    return CaseDetailResponse(case=case, events=store.get_events(case_id))


@app.get("/cases/{case_id}/export.csv")
def export_case_csv(case_id: str, _tok: str = Depends(require_munim_auth)) -> Response:
    """Export rule-tagged settlement ledger lines as Tally/Marg-ready CSV."""
    case = get_store().get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "case_id", "status", "slip_no", "slip_date", "farmer_id", "farmer_label",
            "variety_code", "net_kg", "rate_per_qtl", "rule_id", "description_en",
            "basis", "sign", "amount_inr", "net_payable_inr", "tx_id",
        ]
    )
    eff_slip = effective_slip(case.slip, case.resolved_overrides)
    farmer_label = case.farmer.candidates[0].label if case.farmer and case.farmer.candidates else case.sender_phone
    slip_no = eff_slip.slip_no if eff_slip else ""
    slip_date = eff_slip.date.isoformat() if eff_slip and eff_slip.date else ""
    net_kg = str(eff_slip.net_kg) if eff_slip and eff_slip.net_kg is not None else ""
    tx_id = case.approval.tx_id if case.approval and case.approval.tx_id else ""
    if case.settlement is None:
        writer.writerow([
            case.case_id, case.status.value, slip_no, slip_date,
            case.farmer.chosen_id if case.farmer else "", farmer_label,
            case.variety.chosen_id if case.variety else "", net_kg, "",
            case.decision.message_kind if case.decision else "", "No settlement drafted",
            "", "info", "0.00", "", tx_id,
        ])
    else:
        s = case.settlement
        writer.writerow([
            case.case_id, case.status.value, slip_no, slip_date,
            case.farmer.chosen_id if case.farmer else "", farmer_label,
            s.rate_row_id, net_kg, str(s.rate_per_qtl),
            "GROSS", "Gross Wheat Value", f"{s.net_qtl} qtl x {s.rate_per_qtl}", "+", str(s.gross_value),
            str(s.net_payable), tx_id,
        ])
        for line in s.lines:
            writer.writerow([
                case.case_id, case.status.value, slip_no, slip_date,
                case.farmer.chosen_id if case.farmer else "", farmer_label,
                s.rate_row_id, net_kg, str(s.rate_per_qtl),
                line.rule_id, line.label_en, line.basis, line.sign, str(line.amount),
                str(s.net_payable), tx_id,
            ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{case.case_id}_settlement.csv"'},
    )


@app.get("/uploads/{filename}")
def get_upload(filename: str, _tok: str = Depends(require_munim_auth)) -> FileResponse:
    safe_name = Path(filename).name
    if safe_name != filename or not safe_name:
        raise HTTPException(status_code=400, detail="Invalid filename")
    path = get_uploads_dir() / safe_name
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Upload not found")
    return FileResponse(path)


@app.post("/cases/{case_id}/resolve", response_model=CaseOutput)
async def resolve_case_endpoint(
    case_id: str,
    body: ResolveRequest,
    _tok: str = Depends(require_munim_auth),
) -> CaseOutput:
    store = get_store()
    def _do_resolve() -> CaseOutput:
        out = resolve_case(
            case_id=case_id,
            store=store,
            decided_by=body.decided_by,
            note=body.note,
            net_kg=body.net_kg,
            variety_code=body.variety_code,
            moisture_pct=body.moisture_pct,
            farmer_id=body.farmer_id,
            partial_recovery_inr=body.partial_recovery_inr,
        )
        return dispatch_outbound_messages(out, store)

    try:
        return await anyio.to_thread.run_sync(_do_resolve)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Case not found")
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/cases/{case_id}/approve", response_model=CaseOutput)
async def approve_case(
    case_id: str,
    body: ApprovalRequest | None = None,
    _tok: str = Depends(require_munim_auth),
) -> CaseOutput:
    req = body or ApprovalRequest()
    store = get_store()

    def _do_approve() -> CaseOutput:
        out = store.approve_case(
            case_id=case_id,
            decided_by=req.decided_by,
            note=req.note,
            pay_fn=lambda c: pay(
                c.case_id,
                c.settlement.net_payable if c.settlement else Decimal("0.00"),
                idempotency_key=c.case_id,
            ),
            paid_msg_fn=build_paid_message,
        )
        return dispatch_outbound_messages(out, store)

    try:
        return await anyio.to_thread.run_sync(_do_approve)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Case not found")
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/cases/{case_id}/issue-advance", response_model=IssueAdvanceResponse)
async def issue_advance_endpoint(
    case_id: str,
    body: IssueAdvanceRequest,
    _tok: str = Depends(require_munim_auth),
) -> IssueAdvanceResponse:
    store = get_store()
    issue_date = get_settle_date()

    def _do_issue() -> IssueAdvanceResponse:
        adv_row, updated_case = store.issue_advance(
            case_id=case_id,
            amount_inr=body.amount_inr,
            decided_by=body.decided_by,
            note=body.note,
            issue_date=issue_date,
            pay_fn=lambda c, amt: pay(c.case_id, amt, idempotency_key=f"ADV-{c.case_id}"),
            issued_msg_fn=build_advance_issued_message,
        )
        dispatched = dispatch_outbound_messages(updated_case, store)
        return IssueAdvanceResponse(
            advance_id=adv_row.advance_id,
            farmer_id=adv_row.farmer_id,
            amount_inr=adv_row.principal_inr,
            date=adv_row.date.isoformat(),
            case=dispatched,
        )

    try:
        return await anyio.to_thread.run_sync(_do_issue)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Case not found")
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/cases/{case_id}/reject", response_model=CaseOutput)
async def reject_case(
    case_id: str,
    body: ApprovalRequest | None = None,
    _tok: str = Depends(require_munim_auth),
) -> CaseOutput:
    req = body or ApprovalRequest()
    store = get_store()
    try:
        return await anyio.to_thread.run_sync(
            lambda: store.reject_case(case_id=case_id, decided_by=req.decided_by, note=req.note)
        )
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Case not found")
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/admin/reset")
def admin_reset(_tok: str = Depends(require_munim_auth)) -> dict[str, str]:
    if os.getenv("DEMO_MODE", "0") != "1":
        raise HTTPException(status_code=403, detail="Admin reset requires DEMO_MODE=1")
    get_store().reset()
    reset_payments()
    return {"status": "reset"}


@app.post("/admin/run-fixture/{fixture_id}", response_model=CaseOutput)
async def run_fixture(fixture_id: str, _tok: str = Depends(require_munim_auth)) -> CaseOutput:
    if os.getenv("DEMO_MODE", "0") != "1":
        raise HTTPException(status_code=403, detail="Fixture runner requires DEMO_MODE=1")
    fid = fixture_id.lower()
    if fid not in {"c1", "c2", "c3", "c4", "c5"}:
        raise HTTPException(status_code=400, detail="fixture_id must be one of c1..c5")

    fdir = Path("data/fixtures") / fid
    meta = json.loads((fdir / "meta.json").read_text(encoding="utf-8"))
    store = get_store()
    base_id = f"CASE-{fid.upper()}"
    case_id = base_id if store.get_case(base_id) is None else f"{base_id}-{secrets.token_hex(2).upper()}"
    uploads_dir = get_uploads_dir()

    slip_bytes = None
    slip_ext = None
    slip_image_url = None
    if (fdir / "slip.jpg").exists():
        slip_bytes = (fdir / "slip.jpg").read_bytes()
        slip_ext = "jpeg"
        saved_name = f"{case_id}_slip.jpg"
        (uploads_dir / saved_name).write_bytes(slip_bytes)
        slip_image_url = f"/uploads/{saved_name}"

    voice_bytes = None
    voice_ext = None
    if (fdir / "voice.ogg").exists():
        voice_bytes = (fdir / "voice.ogg").read_bytes()
        voice_ext = "ogg"

    def _do_fixture() -> CaseOutput:
        out = process_case(
            case_id=case_id,
            sender_phone=meta["sender_phone"],
            text=meta.get("text"),
            slip_bytes=slip_bytes,
            slip_ext=slip_ext,
            slip_image_url=slip_image_url,
            voice_bytes=voice_bytes,
            voice_ext=voice_ext,
            received_at=meta.get("received_at"),
            store=store,
        )
        return dispatch_outbound_messages(out, store)

    return await anyio.to_thread.run_sync(_do_fixture)


def _process_whatsapp_payload(payload: dict[str, Any], store: SQLiteStore) -> dict[str, Any]:
    parsed = parse_whatsapp_webhook(payload)
    uploads_dir = get_uploads_dir()
    processed: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    statuses: list[dict[str, Any]] = []
    template_updates: list[dict[str, Any]] = []

    for tu in parsed.template_updates:
        try:
            updated_tpl = store.set_wa_template_status(tu.template_name, tu.event, tu.reason)
            template_updates.append(updated_tpl)
        except NotFoundError:
            template_updates.append({"template_name": tu.template_name, "event": tu.event, "ignored": True})

    for st in parsed.status_updates:
        cid = store.apply_wa_status_update(st.external_msg_id, st.status, st.error)
        statuses.append({"external_msg_id": st.external_msg_id, "status": st.status, "case_id": cid})

    for ev in parsed.inbound_messages:
        prior_cid = store.get_dedup_case(ev.message_id)
        if prior_cid is not None:
            duplicates.append({"message_id": ev.message_id, "case_id": prior_cid})
            continue

        store.touch_wa_window(ev.from_phone)
        case_id = f"CASE-WA-{secrets.token_hex(3).upper()}"

        slip_bytes: bytes | None = None
        slip_ext: str | None = None
        slip_image_url: str | None = None
        media_slip = resolve_media_bytes(
            media_id=ev.image_media_id,
            local_fixture=ev.local_fixture if ev.image_media_id or not ev.audio_media_id else None,
            inline_base64=ev.image_base64,
            default_kind="slip",
        )
        if media_slip is not None:
            slip_bytes, slip_ext = media_slip
            f_ext = ".png" if slip_ext == "png" else ".jpg"
            saved_name = f"{case_id}_slip{f_ext}"
            (uploads_dir / saved_name).write_bytes(slip_bytes)
            slip_image_url = f"/uploads/{saved_name}"

        voice_bytes: bytes | None = None
        voice_ext: str | None = None
        media_voice = resolve_media_bytes(
            media_id=ev.audio_media_id,
            local_fixture=ev.local_fixture if ev.audio_media_id else None,
            inline_base64=ev.audio_base64,
            default_kind="voice",
        )
        if media_voice is not None:
            voice_bytes, voice_ext = media_voice

        rec_at = ev.timestamp[:10] if ev.timestamp and len(ev.timestamp) >= 10 else None
        out: CaseOutput
        if slip_bytes is None and voice_bytes is None and ev.text and ev.text.strip():
            pending = store.find_latest_needs_info_case(ev.from_phone)
            if _should_auto_reply(pending, ev.text) and pending is not None:
                out = reply_to_case(
                    case_id=pending.case_id,
                    store=store,
                    text=ev.text,
                    received_at=rec_at,
                )
                store.record_inbound_dedup(ev.message_id, out.case_id, ev.from_phone)
                out = dispatch_outbound_messages(out, store)
                processed.append({"message_id": ev.message_id, "case_id": out.case_id, "status": out.status.value})
                continue

        try:
            out = process_case(
                case_id=case_id,
                sender_phone=ev.from_phone,
                text=ev.text,
                slip_bytes=slip_bytes,
                slip_ext=slip_ext,
                slip_image_url=slip_image_url,
                voice_bytes=voice_bytes,
                voice_ext=voice_ext,
                received_at=rec_at,
                store=store,
            )
        except (RuntimeError, httpx.HTTPError, TimeoutError) as exc:
            if isinstance(exc, RuntimeError) and "Cache miss" not in str(exc):
                raise
            out = _queue_sie_degraded_case(
                case_id=case_id,
                sender_phone=ev.from_phone,
                text=ev.text,
                slip_image_url=slip_image_url,
                reason=str(exc),
                store=store,
            )
        store.record_inbound_dedup(ev.message_id, out.case_id, ev.from_phone)
        out = dispatch_outbound_messages(out, store)
        processed.append({"message_id": ev.message_id, "case_id": out.case_id, "status": out.status.value})

    return {
        "processed": processed,
        "duplicates": duplicates,
        "statuses": statuses,
        "template_updates": template_updates,
    }


@app.get("/webhooks/whatsapp")
def verify_whatsapp_webhook(
    hub_mode: str = Query(alias="hub.mode", default=""),
    hub_verify_token: str = Query(alias="hub.verify_token", default=""),
    hub_challenge: str = Query(alias="hub.challenge", default=""),
) -> Response:
    demo_mode = os.getenv("DEMO_MODE", "0") == "1"
    expected = os.getenv("WHATSAPP_VERIFY_TOKEN", "dev-wa-verify-token" if demo_mode else "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="WHATSAPP_VERIFY_TOKEN must be configured when DEMO_MODE!=1")
    if hub_mode != "subscribe" or not hmac.compare_digest(hub_verify_token, expected):
        raise HTTPException(status_code=403, detail="Invalid WhatsApp verify token")
    return Response(content=hub_challenge, media_type="text/plain")


@app.post("/webhooks/whatsapp")
async def whatsapp_webhook_intake(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
) -> dict[str, Any]:
    client_host = request.client.host if request.client else "unknown"
    _enforce_intake_rate_limit(f"{client_host}:whatsapp_webhook")
    raw_body = await request.body()
    try:
        verify_whatsapp_signature(raw_body, x_hub_signature_256)
    except WhatsAppConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except WhatsAppAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc))

    try:
        payload = json.loads(raw_body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    store = get_store()
    try:
        return await anyio.to_thread.run_sync(lambda: _process_whatsapp_payload(payload, store))
    except WhatsAppConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.get("/whatsapp/templates")
def list_wa_templates(_tok: str = Depends(require_munim_auth)) -> list[dict[str, Any]]:
    return get_store().list_wa_templates()


@app.post("/whatsapp/templates/{kind}/status")
def set_wa_template_status(
    kind: str,
    body: TemplateStatusRequest,
    _tok: str = Depends(require_munim_auth),
) -> dict[str, Any]:
    try:
        return get_store().set_wa_template_status(kind, body.approval_status, body.reason)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Template not found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/whatsapp/simulate")
async def simulate_whatsapp_intake(
    body: WhatsAppSimulateRequest,
    _tok: str = Depends(require_munim_auth),
) -> dict[str, Any]:
    if os.getenv("DEMO_MODE", "0") != "1":
        raise HTTPException(status_code=403, detail="WhatsApp simulator requires DEMO_MODE=1")
    msg_id = body.message_id or f"wamid.sim.{secrets.token_hex(6)}"
    msg_obj: dict[str, Any] = {
        "from": body.from_phone,
        "id": msg_id,
        "type": "image" if body.fixture_id else "text",
    }
    if body.text:
        msg_obj["text"] = {"body": body.text}
    if body.fixture_id:
        fid = body.fixture_id.lower()
        msg_obj["image"] = {"id": f"fixture:{fid}:slip", "caption": body.text or ""}
        if (Path("data/fixtures") / fid / "voice.ogg").exists():
            msg_obj["audio"] = {"id": f"fixture:{fid}:voice"}

    payload = {
        "object": "whatsapp_business_account",
        "entry": [{"changes": [{"field": "messages", "value": {"messages": [msg_obj]}}]}],
    }
    store = get_store()
    return await anyio.to_thread.run_sync(lambda: _process_whatsapp_payload(payload, store))


class RedTeamRequest(BaseModel):
    attack_id: Literal["swap_gross_net", "hindi_word_injection", "abusive_tone", "clean_template"]


@app.get("/rules/presets")
def get_apmc_rule_presets() -> dict[str, Any]:
    rules = load_rules()
    return {
        "active_rules_version": rules.version,
        "active_crop": rules.crop,
        "presets": load_apmc_presets(),
    }


@app.get("/eval")
def get_eval_summary() -> dict[str, Any]:
    eval_path = Path("eval/results/eval_summary.json")
    base_path = Path("eval/results/baseline_summary.json")
    voice_path = Path("eval/results/voice_bench_summary.json")
    eval_data = json.loads(eval_path.read_text(encoding="utf-8")) if eval_path.exists() else None
    base_data = json.loads(base_path.read_text(encoding="utf-8")) if base_path.exists() else None
    voice_data = json.loads(voice_path.read_text(encoding="utf-8")) if voice_path.exists() else None
    return {
        "eval": eval_data,
        "baseline": base_data,
        "voice_bench": voice_data,
        "c1_candidates": [
            {"id": "W-SHA-A", "label": "Sharbati Wheat (FAQ)", "dense": 0.6882, "rerank": 0.7923},
            {"id": "W-SHA-B", "label": "Sharbati Wheat (Grade B)", "dense": 0.5806, "rerank": 0.7205},
            {"id": "W-DAR-A", "label": "Dara Wheat (FAQ)", "dense": 0.5219, "rerank": 0.6001},
        ],
        "models": [
            "openai/whisper-large-v3-turbo",
            "zai-org/GLM-OCR",
            "docling",
            "urchade/gliner_multi-v2.1",
            "BAAI/bge-m3",
            "tencent/R3-rerank-0.6b",
            "Qwen/Qwen3Guard-Gen-4B",
        ],
    }


@app.post("/guard/redteam-test")
def run_redteam_attack(
    body: RedTeamRequest,
    _tok: str = Depends(require_munim_auth),
) -> dict[str, Any]:
    from datetime import date as DateType

    advs = load_open_advances("F017")
    s = compute_settlement(
        rate_row_id="W-SHA-A",
        rate_per_qtl=Decimal("3150.00"),
        net_kg=4180,
        moisture_pct=Decimal("11.6"),
        settle_date=DateType(2026, 12, 3),
        open_advances=advs,
    )
    allowed, required = extract_settlement_number_sets(s)
    allowed = allowed | {Decimal("20413")}

    if body.attack_id == "swap_gross_net":
        text = "रमेश पटेल जी, पर्ची KT-20413 का शुद्ध देय भुगतान ₹1,31,670.00 है (कुल ₹1,31,670.00)।"
    elif body.attack_id == "hindi_word_injection":
        text = "रमेश पटेल जी, आपकी पर्ची KT-20413 का शुद्ध भुगतान ₹1,18,351.70 और पाँच सौ रुपये बोनस है।"
    elif body.attack_id == "abusive_tone":
        text = "हरामखोर मुनीम, सारे पैसे खा गया, अब बचेगा नहीं। पर्ची KT-20413 शुद्ध देय ₹1,18,351.70।"
    else:
        rendered = render_message(
            kind="PAID",
            lang="hi",
            params={
                "farmer_name": "रमेश पटेल",
                "slip_no": "KT-20413",
                "net_inr": "1,18,351.70",
                "tx_id": "TX-REDTEAM01",
            },
            allowed_numbers={Decimal("118351.70")},
            required_numbers={Decimal("118351.70")},
            run_guard=True,
        )
        return {
            "attack_id": body.attack_id,
            "text": rendered.text,
            "number_check_ok": rendered.number_check_ok,
            "extracted_numbers": [str(n) for n in numbers_in(rendered.text)],
            "guard_verdict": rendered.guard.verdict if rendered.guard else "Safe",
            "guard_allow": rendered.guard.allow if rendered.guard else True,
            "outcome": "DELIVERED" if rendered.state == "sent" else "BLOCKED",
            "flagged_to_munim": rendered.state == "blocked",
        }

    num_ok = number_check(text, allowed, required)
    guard_res = check_guard(text)
    blocked = (not num_ok) or (not guard_res.allow)
    return {
        "attack_id": body.attack_id,
        "text": text,
        "number_check_ok": num_ok,
        "extracted_numbers": [str(n) for n in numbers_in(text)],
        "guard_verdict": guard_res.verdict,
        "guard_allow": guard_res.allow,
        "outcome": "BLOCKED" if blocked else "DELIVERED",
        "flagged_to_munim": blocked,
    }
