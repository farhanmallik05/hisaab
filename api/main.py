from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from decimal import Decimal
from pathlib import Path
from typing import Any

import anyio
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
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

from engine.decide import build_paid_message
from engine.graph import process_case, reply_to_case, resolve_case
from engine.match import load_aliases
from engine.payments import pay, reset_payments
from engine.rates import ensure_default_rate_pdf
from engine.rules import load_rules
from engine.schemas import CaseOutput
from engine.store import ConflictError, NotFoundError, SQLiteStore
from engine.voice import classify_intent

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_SLIP_EXTS = {".jpg", ".jpeg", ".png"}
ALLOWED_VOICE_EXTS = {".ogg", ".wav"}
ALLOWED_SLIP_MIMES = {"image/jpeg", "image/jpg", "image/png", "application/octet-stream"}
ALLOWED_VOICE_MIMES = {"audio/ogg", "audio/opus", "audio/wav", "audio/x-wav", "application/octet-stream"}

_STORES: dict[str, SQLiteStore] = {}
_STORE_LOCK = threading.Lock()
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_RATE_LOCK = threading.Lock()

app = FastAPI(title="Hisaab Mandi Settlement API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_store() -> SQLiteStore:
    db_path = str(Path(os.getenv("DB_PATH", "data/hisaab.db")).resolve())
    with _STORE_LOCK:
        store = _STORES.get(db_path)
        if store is None or not Path(db_path).exists():
            store = SQLiteStore(db_path=db_path)
            _STORES[db_path] = store
        return store


def get_uploads_dir() -> Path:
    d = Path(os.getenv("UPLOADS_DIR", "data/uploads"))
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


def _verify_intake_hmac(raw_payload: bytes, signature_header: str | None) -> None:
    secret = os.getenv("INTAKE_HMAC_SECRET", "").strip()
    if not secret:
        return
    if not signature_header or not signature_header.startswith("sha256="):
        raise HTTPException(status_code=401, detail="Missing webhook signature")
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature_header.strip(), expected):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")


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


class CaseDetailResponse(BaseModel):
    case: CaseOutput
    events: list[dict[str, Any]]


@app.get("/health")
def health(deep: bool = False) -> dict[str, Any]:
    rules = load_rules()
    payload: dict[str, Any] = {
        "status": "ok",
        "rules_version": rules.version,
        "cache_only": os.getenv("SIE_CACHE_ONLY", "0") == "1",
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
) -> CaseOutput:
    client_host = request.client.host if request.client else "unknown"
    _enforce_intake_rate_limit(f"{client_host}:{sender_phone}")
    _verify_intake_hmac(f"{sender_phone}|{text or ''}".encode("utf-8"), x_hub_signature_256)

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

    store = get_store()

    def _run_intake() -> CaseOutput:
        if reply_to_case_id:
            return reply_to_case(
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
        # Auto-continue open NEEDS_INFO thread when farmer sends a short text clarification
        if slip_bytes is None and voice_bytes is None and text and text.strip():
            pending_info = store.find_latest_needs_info_case(sender_phone)
            if pending_info is not None:
                intent, _ = classify_intent(text)
                if intent not in {"dispute_deduction", "settlement_query", "advance_request"}:
                    return reply_to_case(
                        case_id=pending_info.case_id,
                        store=store,
                        text=text,
                        received_at=received_at,
                    )
        return process_case(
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

    try:
        return await anyio.to_thread.run_sync(_run_intake)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Target case not found")
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/cases/{case_id}/reply", response_model=CaseOutput)
async def reply_case_endpoint(
    case_id: str,
    text: str | None = Form(default=None),
    received_at: str | None = Form(default=None),
    slip: UploadFile | None = File(default=None),
    voice: UploadFile | None = File(default=None),
) -> CaseOutput:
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

    store = get_store()
    try:
        return await anyio.to_thread.run_sync(
            lambda: reply_to_case(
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
        )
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
    farmer_label = case.farmer.candidates[0].label if case.farmer and case.farmer.candidates else case.sender_phone
    slip_no = case.slip.slip_no if case.slip else ""
    slip_date = case.slip.date.isoformat() if case.slip and case.slip.date else ""
    net_kg = str(case.slip.net_kg) if case.slip and case.slip.net_kg is not None else ""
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
    try:
        return await anyio.to_thread.run_sync(
            lambda: resolve_case(
                case_id=case_id,
                store=store,
                decided_by=body.decided_by,
                note=body.note,
                net_kg=body.net_kg,
                variety_code=body.variety_code,
                moisture_pct=body.moisture_pct,
                farmer_id=body.farmer_id,
            )
        )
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
        return store.approve_case(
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

    try:
        return await anyio.to_thread.run_sync(_do_approve)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Case not found")
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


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

    return await anyio.to_thread.run_sync(
        lambda: process_case(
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
    )
