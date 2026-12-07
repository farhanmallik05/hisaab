from __future__ import annotations

import csv
import json
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Protocol

from engine.money import r2, to_decimal
from engine.rules import AdvanceRow
from engine.schemas import ApprovalRecord, CaseOutput, Message, Status
from engine.whatsapp import load_whatsapp_templates


class ConflictError(RuntimeError):
    """Raised when an atomic conditional state transition fails."""


class NotFoundError(KeyError):
    """Raised when a case ID does not exist."""


class Store(Protocol):
    def save_case(self, case: CaseOutput) -> None: ...
    def append_event(self, case_id: str, node: str, kind: str, data: dict[str, Any]) -> None: ...
    def get_case(self, case_id: str) -> CaseOutput | None: ...
    def get_events(self, case_id: str) -> list[dict[str, Any]]: ...
    def list_cases(self, status: str | None = None, limit: int = 200, offset: int = 0) -> list[CaseOutput]: ...
    def list_farmer_cases(self, farmer_id: str, statuses: tuple[str, ...]) -> list[CaseOutput]: ...
    def find_latest_needs_info_case(self, sender_phone: str) -> CaseOutput | None: ...
    def list_open_advances(self, farmer_id: str) -> list[AdvanceRow]: ...
    def get_advances_by_ids(self, adv_ids: list[str]) -> list[AdvanceRow]: ...
    def approve_case(
        self,
        case_id: str,
        decided_by: str,
        note: str,
        pay_fn: Callable[[CaseOutput], str],
        paid_msg_fn: Callable[[CaseOutput, str], Message],
    ) -> CaseOutput: ...
    def reject_case(self, case_id: str, decided_by: str, note: str) -> CaseOutput: ...
    def issue_advance(
        self,
        case_id: str,
        amount_inr: Decimal,
        decided_by: str,
        note: str,
        issue_date: date,
        pay_fn: Callable[[CaseOutput, Decimal], str],
        issued_msg_fn: Callable[[CaseOutput, AdvanceRow, Decimal, Decimal, str], Message],
    ) -> tuple[AdvanceRow, CaseOutput]: ...
    def reset(self) -> None: ...


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SQLiteStore:
    """SQLite WAL-mode persistence with BEGIN IMMEDIATE atomic approvals and advance recovery."""

    def __init__(
        self,
        db_path: Path | str = "data/hisaab.db",
        advances_csv: Path = Path("data/ledger/advances.csv"),
    ) -> None:
        self.db_path = Path(db_path)
        self.advances_csv = advances_csv
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0, isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA temp_store=MEMORY;")
        return conn

    def _seed_advances(self, conn: sqlite3.Connection) -> None:
        if not self.advances_csv.exists():
            return
        with self.advances_csv.open("r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO advances
                        (advance_id, farmer_id, date, principal_inr, status, note, recovered_case_id, recovered_at)
                    VALUES (?, ?, ?, ?, ?, ?, NULL, NULL)
                    """,
                    (
                        row["advance_id"].strip(),
                        row["farmer_id"].strip(),
                        row["date"].strip(),
                        str(r2(to_decimal(row["principal_inr"].strip()))),
                        row["status"].strip().lower(),
                        row.get("note", "").strip(),
                    ),
                )

    def _seed_wa_templates(self, conn: sqlite3.Connection) -> None:
        now = _utc_now().isoformat()
        for kind, tpl in load_whatsapp_templates().items():
            conn.execute(
                """
                INSERT OR IGNORE INTO wa_templates
                    (kind, template_name, category, approval_status, reason, updated_at)
                VALUES (?, ?, ?, ?, '', ?)
                """,
                (kind, tpl["template_name"], tpl["category"], tpl["approval_status"], now),
            )

    def _init_schema(self) -> None:
        with closing(self._connect()) as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                PRAGMA foreign_keys=ON;

                CREATE TABLE IF NOT EXISTS cases (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    farmer_id TEXT,
                    sender_phone TEXT NOT NULL,
                    intent TEXT,
                    output_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS case_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
                    ts TEXT NOT NULL,
                    node TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    data_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS approvals (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL UNIQUE REFERENCES cases(id) ON DELETE CASCADE,
                    decision TEXT NOT NULL CHECK (decision IN ('approve', 'reject')),
                    decided_by TEXT NOT NULL,
                    note TEXT NOT NULL,
                    tx_id TEXT,
                    ts TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS advances (
                    advance_id TEXT PRIMARY KEY,
                    farmer_id TEXT NOT NULL,
                    date TEXT NOT NULL,
                    principal_inr TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('open', 'recovered', 'closed')),
                    note TEXT NOT NULL DEFAULT '',
                    recovered_case_id TEXT,
                    recovered_at TEXT
                );

                CREATE TABLE IF NOT EXISTS inbound_dedup (
                    msg_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL,
                    sender_phone TEXT NOT NULL,
                    ts TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS wa_customer_windows (
                    phone_digits TEXT PRIMARY KEY,
                    last_inbound_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS wa_templates (
                    kind TEXT PRIMARY KEY,
                    template_name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    approval_status TEXT NOT NULL CHECK (approval_status IN ('APPROVED', 'PENDING', 'REJECTED')),
                    reason TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS wa_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
                    recipient TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    external_msg_id TEXT,
                    mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    template_name TEXT,
                    template_status TEXT,
                    error TEXT,
                    ts TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_cases_status_created ON cases (status, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_cases_farmer_status ON cases (farmer_id, status, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_case_events_case ON case_events (case_id, id);
                CREATE INDEX IF NOT EXISTS idx_advances_farmer_status ON advances (farmer_id, status, date);
                CREATE INDEX IF NOT EXISTS idx_wa_outbox_ext_id ON wa_outbox (external_msg_id);
                """
            )
            cnt = conn.execute("SELECT COUNT(*) FROM advances").fetchone()[0]
            if cnt == 0:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    self._seed_advances(conn)
                    conn.execute("COMMIT")
                except Exception:
                    conn.execute("ROLLBACK")
                    raise
            tpl_cnt = conn.execute("SELECT COUNT(*) FROM wa_templates").fetchone()[0]
            if tpl_cnt == 0:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    self._seed_wa_templates(conn)
                    conn.execute("COMMIT")
                except Exception:
                    conn.execute("ROLLBACK")
                    raise

    @staticmethod
    def _phone_digits(phone: str) -> str:
        d = "".join(ch for ch in phone if ch.isdigit())
        return d[-10:] if len(d) >= 10 else d

    def get_dedup_case(self, msg_id: str) -> str | None:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT case_id FROM inbound_dedup WHERE msg_id = ?", (msg_id,)).fetchone()
            return str(row["case_id"]) if row else None

    def record_inbound_dedup(self, msg_id: str, case_id: str, sender_phone: str) -> None:
        now = _utc_now().isoformat()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    "INSERT OR IGNORE INTO inbound_dedup (msg_id, case_id, sender_phone, ts) VALUES (?, ?, ?, ?)",
                    (msg_id, case_id, sender_phone, now),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def touch_wa_window(self, sender_phone: str, inbound_at: datetime | None = None) -> None:
        digits = self._phone_digits(sender_phone)
        if not digits:
            return
        ts = (inbound_at or _utc_now()).isoformat()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO wa_customer_windows (phone_digits, last_inbound_at)
                    VALUES (?, ?)
                    ON CONFLICT(phone_digits) DO UPDATE SET last_inbound_at=excluded.last_inbound_at
                    """,
                    (digits, ts),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def is_within_wa_window(self, sender_phone: str, hours: int = 24) -> bool:
        digits = self._phone_digits(sender_phone)
        if not digits:
            return False
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT last_inbound_at FROM wa_customer_windows WHERE phone_digits = ?",
                (digits,),
            ).fetchone()
            if row is None:
                return False
            try:
                dt = datetime.fromisoformat(str(row["last_inbound_at"]))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return (_utc_now() - dt) <= timedelta(hours=hours)
            except ValueError:
                return False

    def list_wa_templates(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT kind, template_name, category, approval_status, reason, updated_at FROM wa_templates ORDER BY kind ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_wa_template(self, kind: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT kind, template_name, category, approval_status, reason, updated_at FROM wa_templates WHERE kind = ?",
                (kind,),
            ).fetchone()
            return dict(row) if row else None

    def set_wa_template_status(self, kind_or_name: str, approval_status: str, reason: str = "") -> dict[str, Any]:
        status_clean = approval_status.strip().upper()
        if status_clean not in {"APPROVED", "PENDING", "REJECTED"}:
            raise ValueError(f"Unsupported approval_status: {approval_status}")
        now = _utc_now().isoformat()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    """
                    UPDATE wa_templates
                    SET approval_status = ?, reason = ?, updated_at = ?
                    WHERE kind = ? OR template_name = ?
                    """,
                    (status_clean, reason, now, kind_or_name, kind_or_name),
                )
                if cur.rowcount == 0:
                    conn.execute("ROLLBACK")
                    raise NotFoundError(kind_or_name)
                row = conn.execute(
                    "SELECT kind, template_name, category, approval_status, reason, updated_at FROM wa_templates WHERE kind = ? OR template_name = ?",
                    (kind_or_name, kind_or_name),
                ).fetchone()
                conn.execute("COMMIT")
                return dict(row)
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise

    def record_wa_outbox(
        self,
        *,
        case_id: str,
        recipient: str,
        kind: str,
        external_msg_id: str | None,
        mode: str,
        status: str,
        template_name: str | None,
        template_status: str | None,
        error: str | None = None,
    ) -> None:
        now = _utc_now().isoformat()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO wa_outbox
                        (case_id, recipient, kind, external_msg_id, mode, status, template_name, template_status, error, ts)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (case_id, recipient, kind, external_msg_id, mode, status, template_name, template_status, error, now),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def apply_wa_status_update(self, external_msg_id: str, status: str, error: str | None = None) -> str | None:
        now = _utc_now().isoformat()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT case_id FROM wa_outbox WHERE external_msg_id = ? ORDER BY id DESC LIMIT 1",
                    (external_msg_id,),
                ).fetchone()
                if row is None:
                    conn.execute("COMMIT")
                    return None
                case_id = str(row["case_id"])
                conn.execute(
                    "UPDATE wa_outbox SET status = ?, error = ? WHERE external_msg_id = ?",
                    (status, error, external_msg_id),
                )
                c_row = conn.execute("SELECT output_json FROM cases WHERE id = ?", (case_id,)).fetchone()
                if c_row is not None:
                    case = CaseOutput.model_validate_json(c_row["output_json"])
                    new_msgs = []
                    for m in case.messages:
                        if m.external_msg_id == external_msg_id:
                            new_msgs.append(m.model_copy(update={"delivery_status": status, "delivery_error": error}))
                        else:
                            new_msgs.append(m)
                    case.messages = new_msgs
                    conn.execute(
                        "UPDATE cases SET output_json = ?, updated_at = ? WHERE id = ?",
                        (case.model_dump_json(), now, case_id),
                    )
                    conn.execute(
                        "INSERT INTO case_events (case_id, ts, node, kind, data_json) VALUES (?, ?, ?, ?, ?)",
                        (
                            case_id,
                            now,
                            "whatsapp",
                            "WHATSAPP_STATUS_UPDATE",
                            json.dumps({"external_msg_id": external_msg_id, "status": status, "error": error}),
                        ),
                    )
                conn.execute("COMMIT")
                return case_id
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise

    def ping(self) -> bool:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT 1").fetchone()
            return row is not None and row[0] == 1

    def list_open_advances(self, farmer_id: str) -> list[AdvanceRow]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT advance_id, farmer_id, date, principal_inr, status, note FROM advances WHERE farmer_id = ? AND status = 'open' ORDER BY date ASC",
                (farmer_id,),
            ).fetchall()
            return [
                AdvanceRow(
                    advance_id=r["advance_id"],
                    farmer_id=r["farmer_id"],
                    date=date.fromisoformat(r["date"]),
                    principal_inr=r2(to_decimal(r["principal_inr"])),
                    status=r["status"],
                    note=r["note"],
                )
                for r in rows
            ]

    def get_advances_by_ids(self, adv_ids: list[str]) -> list[AdvanceRow]:
        if not adv_ids:
            return []
        placeholders = ",".join("?" for _ in adv_ids)
        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"SELECT advance_id, farmer_id, date, principal_inr, status, note FROM advances WHERE advance_id IN ({placeholders})",
                tuple(adv_ids),
            ).fetchall()
            return [
                AdvanceRow(
                    advance_id=r["advance_id"],
                    farmer_id=r["farmer_id"],
                    date=date.fromisoformat(r["date"]),
                    principal_inr=r2(to_decimal(r["principal_inr"])),
                    status=r["status"],
                    note=r["note"],
                )
                for r in rows
            ]

    def save_case(self, case: CaseOutput) -> None:
        now = _utc_now().isoformat()
        farmer_id = case.farmer.chosen_id if case.farmer else None
        intent = case.voice.intent if case.voice else None
        payload = case.model_dump_json()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO cases (id, created_at, updated_at, status, farmer_id, sender_phone, intent, output_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        updated_at=excluded.updated_at,
                        status=excluded.status,
                        farmer_id=excluded.farmer_id,
                        intent=excluded.intent,
                        output_json=excluded.output_json
                    """,
                    (case.case_id, now, now, case.status.value, farmer_id, case.sender_phone, intent, payload),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def append_event(self, case_id: str, node: str, kind: str, data: dict[str, Any]) -> None:
        now = _utc_now().isoformat()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    "INSERT INTO case_events (case_id, ts, node, kind, data_json) VALUES (?, ?, ?, ?, ?)",
                    (case_id, now, node, kind, json.dumps(data, ensure_ascii=False, default=str)),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def get_case(self, case_id: str) -> CaseOutput | None:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT output_json FROM cases WHERE id = ?", (case_id,)).fetchone()
            if row is None:
                return None
            return CaseOutput.model_validate_json(row["output_json"])

    def get_events(self, case_id: str) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT id, case_id, ts, node, kind, data_json FROM case_events WHERE case_id = ? ORDER BY id ASC",
                (case_id,),
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "case_id": r["case_id"],
                    "ts": r["ts"],
                    "node": r["node"],
                    "kind": r["kind"],
                    "data": json.loads(r["data_json"]),
                }
                for r in rows
            ]

    def list_cases(self, status: str | None = None, limit: int = 200, offset: int = 0) -> list[CaseOutput]:
        with closing(self._connect()) as conn:
            if status and status != "ALL":
                rows = conn.execute(
                    "SELECT output_json FROM cases WHERE status = ? ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?",
                    (status, limit, offset),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT output_json FROM cases ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                ).fetchall()
            return [CaseOutput.model_validate_json(r["output_json"]) for r in rows]

    def list_farmer_cases(self, farmer_id: str, statuses: tuple[str, ...]) -> list[CaseOutput]:
        if not statuses:
            return []
        placeholders = ",".join("?" for _ in statuses)
        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"SELECT output_json FROM cases WHERE farmer_id = ? AND status IN ({placeholders}) ORDER BY created_at DESC, rowid DESC",
                (farmer_id, *statuses),
            ).fetchall()
            return [CaseOutput.model_validate_json(r["output_json"]) for r in rows]

    def find_latest_needs_info_case(self, sender_phone: str) -> CaseOutput | None:
        digits = "".join(ch for ch in sender_phone if ch.isdigit())[-10:]
        if not digits:
            return None
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT sender_phone, output_json FROM cases WHERE status = 'NEEDS_INFO' ORDER BY updated_at DESC, rowid DESC LIMIT 20"
            ).fetchall()
            for r in rows:
                r_digits = "".join(ch for ch in r["sender_phone"] if ch.isdigit())[-10:]
                if r_digits == digits:
                    return CaseOutput.model_validate_json(r["output_json"])
            return None

    def approve_case(
        self,
        case_id: str,
        decided_by: str,
        note: str,
        pay_fn: Callable[[CaseOutput], str],
        paid_msg_fn: Callable[[CaseOutput, str], Message],
    ) -> CaseOutput:
        now = _utc_now()
        now_iso = now.isoformat()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute("SELECT status, output_json FROM cases WHERE id = ?", (case_id,)).fetchone()
                if row is None:
                    conn.execute("ROLLBACK")
                    raise NotFoundError(case_id)

                cur = conn.execute(
                    "UPDATE cases SET status='PAID', updated_at=? WHERE id=? AND status='PENDING_APPROVAL'",
                    (now_iso, case_id),
                )
                if cur.rowcount != 1:
                    conn.execute("ROLLBACK")
                    raise ConflictError(f"Case {case_id} is in status {row['status']}, expected PENDING_APPROVAL")

                case = CaseOutput.model_validate_json(row["output_json"])

                # Atomically recover full or partial open advances settled by this case (prevents double-recovery)
                recovered_adv_ids: list[str] = []
                rollover_updates: dict[str, str] = {}
                if case.settlement is not None:
                    adv_lines = [
                        (line.rule_id.replace("ADV_PRINCIPAL_", ""), r2(line.amount))
                        for line in case.settlement.lines
                        if line.rule_id.startswith("ADV_PRINCIPAL_") and line.amount > Decimal("0.00")
                    ]
                    for adv_id, rec_amt in adv_lines:
                        adv_row = conn.execute(
                            "SELECT principal_inr, note FROM advances WHERE advance_id=? AND status='open'",
                            (adv_id,),
                        ).fetchone()
                        if adv_row is None:
                            conn.execute("ROLLBACK")
                            raise ConflictError(
                                f"Advance {adv_id} is no longer open (already recovered); re-resolve {case_id} before paying"
                            )
                        orig_principal = r2(to_decimal(adv_row["principal_inr"]))
                        if rec_amt < orig_principal:
                            rem_principal = r2(orig_principal - rec_amt)
                            new_note = (adv_row["note"] or "").strip()
                            suffix = f"Partial ₹{rec_amt} recovered on {case_id}"
                            merged_note = f"{new_note} | {suffix}" if new_note else suffix
                            adv_cur = conn.execute(
                                "UPDATE advances SET principal_inr=?, note=? WHERE advance_id=? AND status='open'",
                                (str(rem_principal), merged_note, adv_id),
                            )
                            if adv_cur.rowcount != 1:
                                conn.execute("ROLLBACK")
                                raise ConflictError(f"Advance {adv_id} concurrent modification")
                            rollover_updates[adv_id] = str(rem_principal)
                        else:
                            adv_cur = conn.execute(
                                "UPDATE advances SET status='recovered', recovered_case_id=?, recovered_at=? WHERE advance_id=? AND status='open'",
                                (case_id, now_iso, adv_id),
                            )
                            if adv_cur.rowcount != 1:
                                conn.execute("ROLLBACK")
                                raise ConflictError(
                                    f"Advance {adv_id} is no longer open (already recovered); re-resolve {case_id} before paying"
                                )
                            recovered_adv_ids.append(adv_id)

                tx_id = pay_fn(case)
                approval_id = f"APR-{case_id}"
                conn.execute(
                    """
                    INSERT INTO approvals (id, case_id, decision, decided_by, note, tx_id, ts)
                    VALUES (?, ?, 'approve', ?, ?, ?, ?)
                    """,
                    (approval_id, case_id, decided_by, note, tx_id, now_iso),
                )

                updated_messages: list[Message] = []
                for m in case.messages:
                    if m.state == "queued" and m.number_check_ok and (m.guard is None or m.guard.allow):
                        updated_messages.append(m.model_copy(update={"state": "sent"}))
                    else:
                        updated_messages.append(m)
                paid_msg = paid_msg_fn(case, tx_id)
                updated_messages.append(paid_msg)

                case.status = Status.PAID
                case.approval = ApprovalRecord(
                    decision="approve",
                    decided_by=decided_by,
                    note=note,
                    tx_id=tx_id,
                    ts=now,
                )
                case.messages = updated_messages

                conn.execute(
                    "UPDATE cases SET output_json = ? WHERE id = ?",
                    (case.model_dump_json(), case_id),
                )
                conn.execute(
                    "INSERT INTO case_events (case_id, ts, node, kind, data_json) VALUES (?, ?, ?, ?, ?)",
                    (
                        case_id,
                        now_iso,
                        "approval",
                        "APPROVED",
                        json.dumps(
                            {
                                "decided_by": decided_by,
                                "tx_id": tx_id,
                                "note": note,
                                "recovered_advances": recovered_adv_ids,
                                "rollover_balances": rollover_updates,
                            }
                        ),
                    ),
                )
                conn.execute("COMMIT")
                return case
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise

    def reject_case(self, case_id: str, decided_by: str, note: str) -> CaseOutput:
        now = _utc_now()
        now_iso = now.isoformat()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute("SELECT status, output_json FROM cases WHERE id = ?", (case_id,)).fetchone()
                if row is None:
                    conn.execute("ROLLBACK")
                    raise NotFoundError(case_id)

                cur = conn.execute(
                    """
                    UPDATE cases SET status='REJECTED', updated_at=?
                    WHERE id=? AND (status='PENDING_APPROVAL' OR (status='HELD' AND intent='advance_request'))
                    """,
                    (now_iso, case_id),
                )
                if cur.rowcount != 1:
                    conn.execute("ROLLBACK")
                    raise ConflictError(f"Case {case_id} is in status {row['status']}, expected PENDING_APPROVAL")

                case = CaseOutput.model_validate_json(row["output_json"])
                conn.execute(
                    """
                    INSERT INTO approvals (id, case_id, decision, decided_by, note, tx_id, ts)
                    VALUES (?, ?, 'reject', ?, ?, NULL, ?)
                    """,
                    (f"APR-{case_id}", case_id, decided_by, note, now_iso),
                )
                case.status = Status.REJECTED
                case.approval = ApprovalRecord(
                    decision="reject",
                    decided_by=decided_by,
                    note=note,
                    tx_id=None,
                    ts=now,
                )
                conn.execute(
                    "UPDATE cases SET output_json = ? WHERE id = ?",
                    (case.model_dump_json(), case_id),
                )
                conn.execute(
                    "INSERT INTO case_events (case_id, ts, node, kind, data_json) VALUES (?, ?, ?, ?, ?)",
                    (
                        case_id,
                        now_iso,
                        "approval",
                        "REJECTED",
                        json.dumps({"decided_by": decided_by, "note": note}),
                    ),
                )
                conn.execute("COMMIT")
                return case
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise

    def issue_advance(
        self,
        case_id: str,
        amount_inr: Decimal,
        decided_by: str,
        note: str,
        issue_date: date,
        pay_fn: Callable[[CaseOutput, Decimal], str],
        issued_msg_fn: Callable[[CaseOutput, AdvanceRow, Decimal, Decimal, str], Message],
    ) -> tuple[AdvanceRow, CaseOutput]:
        amt = r2(to_decimal(amount_inr))
        if amt <= Decimal("0"):
            raise ValueError("Advance amount must be greater than zero")
        now = _utc_now()
        now_iso = now.isoformat()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute("SELECT status, output_json FROM cases WHERE id = ?", (case_id,)).fetchone()
                if row is None:
                    conn.execute("ROLLBACK")
                    raise NotFoundError(case_id)
                case = CaseOutput.model_validate_json(row["output_json"])
                if case.decision is None or case.decision.message_kind != "ADVANCE_STATUS":
                    conn.execute("ROLLBACK")
                    raise ConflictError(f"Case {case_id} is not an ADVANCE_STATUS request")
                if case.farmer is None or not case.farmer.chosen_id:
                    conn.execute("ROLLBACK")
                    raise ConflictError(f"Case {case_id} has no verified farmer_id")

                cur = conn.execute(
                    "UPDATE cases SET status='PAID', updated_at=? WHERE id=? AND status='HELD'",
                    (now_iso, case_id),
                )
                if cur.rowcount != 1:
                    conn.execute("ROLLBACK")
                    raise ConflictError(f"Case {case_id} is in status {row['status']}, expected HELD")

                farmer_id = case.farmer.chosen_id
                base_adv_id = f"A-{case_id.removeprefix('CASE-')[:8]}"
                adv_id = base_adv_id
                idx = 2
                while conn.execute("SELECT 1 FROM advances WHERE advance_id = ?", (adv_id,)).fetchone() is not None:
                    adv_id = f"{base_adv_id}-{idx}"
                    idx += 1

                adv_note = note.strip() or f"Issued from {case_id}"
                conn.execute(
                    """
                    INSERT INTO advances
                        (advance_id, farmer_id, date, principal_inr, status, note, recovered_case_id, recovered_at)
                    VALUES (?, ?, ?, ?, 'open', ?, NULL, NULL)
                    """,
                    (adv_id, farmer_id, issue_date.isoformat(), str(amt), adv_note),
                )

                open_rows = conn.execute(
                    "SELECT principal_inr FROM advances WHERE farmer_id = ? AND status = 'open'",
                    (farmer_id,),
                ).fetchall()
                open_total = sum((r2(to_decimal(r["principal_inr"])) for r in open_rows), Decimal("0.00"))

                adv_row = AdvanceRow(
                    advance_id=adv_id,
                    farmer_id=farmer_id,
                    date=issue_date,
                    principal_inr=amt,
                    status="open",
                    note=adv_note,
                )

                tx_id = pay_fn(case, amt)
                conn.execute(
                    """
                    INSERT INTO approvals (id, case_id, decision, decided_by, note, tx_id, ts)
                    VALUES (?, ?, 'approve', ?, ?, ?, ?)
                    """,
                    (f"APR-{case_id}", case_id, decided_by, adv_note, tx_id, now_iso),
                )

                issued_msg = issued_msg_fn(case, adv_row, amt, open_total, tx_id)
                case.status = Status.PAID
                case.approval = ApprovalRecord(
                    decision="approve",
                    decided_by=decided_by,
                    note=adv_note,
                    tx_id=tx_id,
                    ts=now,
                )
                case.messages = list(case.messages) + [issued_msg]

                conn.execute(
                    "UPDATE cases SET output_json = ? WHERE id = ?",
                    (case.model_dump_json(), case_id),
                )
                conn.execute(
                    "INSERT INTO case_events (case_id, ts, node, kind, data_json) VALUES (?, ?, ?, ?, ?)",
                    (
                        case_id,
                        now_iso,
                        "advance",
                        "ADVANCE_ISSUED",
                        json.dumps(
                            {
                                "advance_id": adv_id,
                                "farmer_id": farmer_id,
                                "amount_inr": str(amt),
                                "open_total_inr": str(open_total),
                                "decided_by": decided_by,
                                "tx_id": tx_id,
                            }
                        ),
                    ),
                )
                conn.execute("COMMIT")
                return adv_row, case
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise

    def reset(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute("DELETE FROM approvals")
                conn.execute("DELETE FROM case_events")
                conn.execute("DELETE FROM wa_outbox")
                conn.execute("DELETE FROM cases")
                conn.execute("DELETE FROM advances")
                conn.execute("DELETE FROM inbound_dedup")
                conn.execute("DELETE FROM wa_customer_windows")
                conn.execute("DELETE FROM wa_templates")
                self._seed_advances(conn)
                self._seed_wa_templates(conn)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise


def create_store(
    *,
    db_path: Path | str = "data/hisaab.db",
    database_url: str | None = None,
    advances_csv: Path = Path("data/ledger/advances.csv"),
) -> Store:
    """Create persistent PostgresStore when DATABASE_URL is configured, else SQLiteStore."""
    import os

    url = (database_url if database_url is not None else os.getenv("DATABASE_URL", "")).strip()
    if url.startswith(("postgres://", "postgresql://")):
        from engine.store_pg import PostgresStore

        return PostgresStore(dsn=url, advances_csv=advances_csv)
    return SQLiteStore(db_path=db_path, advances_csv=advances_csv)
