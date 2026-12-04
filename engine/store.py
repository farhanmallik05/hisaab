from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Protocol

from engine.schemas import ApprovalRecord, CaseOutput, Message, Status


class ConflictError(RuntimeError):
    """Raised when an atomic conditional state transition fails."""


class NotFoundError(KeyError):
    """Raised when a case ID does not exist."""


class Store(Protocol):
    def save_case(self, case: CaseOutput) -> None: ...
    def append_event(self, case_id: str, node: str, kind: str, data: dict[str, Any]) -> None: ...
    def get_case(self, case_id: str) -> CaseOutput | None: ...
    def get_events(self, case_id: str) -> list[dict[str, Any]]: ...
    def list_cases(self, status: str | None = None) -> list[CaseOutput]: ...
    def list_farmer_cases(self, farmer_id: str, statuses: tuple[str, ...]) -> list[CaseOutput]: ...
    def approve_case(
        self,
        case_id: str,
        decided_by: str,
        note: str,
        pay_fn: Callable[[CaseOutput], str],
        paid_msg_fn: Callable[[CaseOutput, str], Message],
    ) -> CaseOutput: ...
    def reject_case(self, case_id: str, decided_by: str, note: str) -> CaseOutput: ...
    def reset(self) -> None: ...


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SQLiteStore:
    """SQLite WAL-mode persistence with BEGIN IMMEDIATE atomic approvals."""

    def __init__(self, db_path: Path | str = "data/hisaab.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0, isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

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
                """
            )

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

    def list_cases(self, status: str | None = None) -> list[CaseOutput]:
        with closing(self._connect()) as conn:
            if status and status != "ALL":
                rows = conn.execute(
                    "SELECT output_json FROM cases WHERE status = ? ORDER BY created_at DESC, rowid DESC",
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT output_json FROM cases ORDER BY created_at DESC, rowid DESC"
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
                tx_id = pay_fn(case)
                approval_id = f"APR-{case_id}"
                conn.execute(
                    """
                    INSERT INTO approvals (id, case_id, decision, decided_by, note, tx_id, ts)
                    VALUES (?, ?, 'approve', ?, ?, ?, ?)
                    """,
                    (approval_id, case_id, decided_by, note, tx_id, now_iso),
                )

                # Release queued SETTLEMENT messages to sent, and append guarded PAID message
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
                        json.dumps({"decided_by": decided_by, "tx_id": tx_id, "note": note}),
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
                    "UPDATE cases SET status='REJECTED', updated_at=? WHERE id=? AND status='PENDING_APPROVAL'",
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

    def reset(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute("DELETE FROM approvals")
                conn.execute("DELETE FROM case_events")
                conn.execute("DELETE FROM cases")
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
