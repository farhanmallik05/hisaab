from __future__ import annotations

import hmac
import json
import os
import secrets
from decimal import Decimal
from pathlib import Path
from typing import Any

import anyio
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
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
from engine.graph import process_case
from engine.payments import pay, reset_payments
from engine.rules import load_rules
from engine.schemas import CaseOutput
from engine.store import ConflictError, NotFoundError, SQLiteStore

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_SLIP_EXTS = {".jpg", ".jpeg", ".png"}
ALLOWED_VOICE_EXTS = {".ogg", ".wav"}
ALLOWED_SLIP_MIMES = {"image/jpeg", "image/jpg", "image/png", "application/octet-stream"}
ALLOWED_VOICE_MIMES = {"audio/ogg", "audio/opus", "audio/wav", "audio/x-wav", "application/octet-stream"}

app = FastAPI(title="Hisaab Mandi Settlement API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_store() -> SQLiteStore:
    db_path = os.getenv("DB_PATH", "data/hisaab.db")
    return SQLiteStore(db_path=db_path)


def get_uploads_dir() -> Path:
    d = Path(os.getenv("UPLOADS_DIR", "data/uploads"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def require_munim_auth(authorization: str | None = Header(default=None)) -> str:
    expected = os.getenv("MUNIM_API_TOKEN", "dev-munim-secret")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Invalid Bearer token")
    return token


class ApprovalRequest(BaseModel):
    decided_by: str = "munim-1"
    note: str = ""


class CaseDetailResponse(BaseModel):
    case: CaseOutput
    events: list[dict[str, Any]]


@app.get("/health")
def health() -> dict[str, Any]:
    rules = load_rules()
    return {
        "status": "ok",
        "rules_version": rules.version,
        "cache_only": os.getenv("SIE_CACHE_ONLY", "0") == "1",
    }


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
    sender_phone: str = Form(...),
    text: str | None = Form(default=None),
    received_at: str | None = Form(default=None),
    slip: UploadFile | None = File(default=None),
    voice: UploadFile | None = File(default=None),
) -> CaseOutput:
    case_id = f"CASE-{secrets.token_hex(4).upper()}"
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
    return await anyio.to_thread.run_sync(
        lambda: process_case(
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
    )


@app.get("/cases", response_model=list[CaseOutput])
def list_cases(status: str | None = None, _tok: str = Depends(require_munim_auth)) -> list[CaseOutput]:
    return get_store().list_cases(status=status)


@app.get("/cases/{case_id}", response_model=CaseDetailResponse)
def get_case(case_id: str, _tok: str = Depends(require_munim_auth)) -> CaseDetailResponse:
    store = get_store()
    case = store.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    return CaseDetailResponse(case=case, events=store.get_events(case_id))


@app.get("/uploads/{filename}")
def get_upload(filename: str, _tok: str = Depends(require_munim_auth)) -> FileResponse:
    safe_name = Path(filename).name
    if safe_name != filename or not safe_name:
        raise HTTPException(status_code=400, detail="Invalid filename")
    path = get_uploads_dir() / safe_name
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Upload not found")
    return FileResponse(path)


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
