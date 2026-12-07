from __future__ import annotations

import csv
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from engine.money import r2, to_decimal
from engine.rules import AdvanceRow
from engine.schemas import ApprovalRecord, CaseOutput, Message, Status
from engine.store import ConflictError, NotFoundError
from engine.whatsapp import load_whatsapp_templates


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PostgresStore:
    """PostgreSQL Store backend matching SQLiteStore's transactional Store contract."""

    def __init__(
        self,
        dsn: str,
        advances_csv: Path = Path("data/ledger/advances.csv"),
    ) -> None:
        try:
            import psycopg  # type: ignore[import-not-found]
            from psycopg.rows import dict_row  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "DATABASE_URL is configured for PostgreSQL, but 'psycopg[binary]' is not installed. "
                "Install with: pip install 'hisaab[postgres]'"
            ) from exc

        self._psycopg = psycopg
        self._dict_row = dict_row
        self.dsn = dsn
        self.advances_csv = advances_csv
        self._init_schema()

    def _connect(self):
        return self._psycopg.connect(self.dsn, row_factory=self._dict_row, autocommit=False)

    def _init_schema(self) -> None:
        ddl = """
        CREATE TABLE IF NOT EXISTS cases (
            id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            status TEXT NOT NULL,
            sender_phone TEXT NOT NULL,
            farmer_id TEXT,
            variety_code TEXT,
            intent TEXT,
            rules_version TEXT NOT NULL,
            net_payable TEXT,
            slip_image_url TEXT,
            output_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS case_events (
            id BIGSERIAL PRIMARY KEY,
            case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
            ts TEXT NOT NULL,
            node TEXT NOT NULL,
            kind TEXT NOT NULL,
            data_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS approvals (
            id TEXT PRIMARY KEY,
            case_id TEXT NOT NULL UNIQUE REFERENCES cases(id) ON DELETE CASCADE,
            decision TEXT NOT NULL,
            decided_by TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            tx_id TEXT,
            ts TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS advances (
            advance_id TEXT PRIMARY KEY,
            farmer_id TEXT NOT NULL,
            date TEXT NOT NULL,
            principal_inr TEXT NOT NULL,
            status TEXT NOT NULL,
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
            approval_status TEXT NOT NULL,
            reason TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS wa_outbox (
            id BIGSERIAL PRIMARY KEY,
            case_id TEXT NOT NULL,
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
        CREATE INDEX IF NOT EXISTS idx_pg_cases_status_created ON cases(status, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_pg_cases_farmer_status ON cases(farmer_id, status);
        CREATE INDEX IF NOT EXISTS idx_pg_case_events_case ON case_events(case_id, id);
        CREATE INDEX IF NOT EXISTS idx_pg_advances_farmer_status ON advances(farmer_id, status);
        CREATE INDEX IF NOT EXISTS idx_pg_wa_outbox_ext_id ON wa_outbox(external_msg_id);
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                for stmt in (s.strip() for s in ddl.split(";") if s.strip()):
                    cur.execute(stmt)
                self._seed_advances(cur)
                self._seed_wa_templates(cur)
            conn.commit()

    def _seed_advances(self, cur: Any) -> None:
        if not self.advances_csv.exists():
            return
        with self.advances_csv.open("r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                cur.execute(
                    """
                    INSERT INTO advances
                        (advance_id, farmer_id, date, principal_inr, status, note, recovered_case_id, recovered_at)
                    VALUES (%s, %s, %s, %s, %s, %s, NULL, NULL)
                    ON CONFLICT (advance_id) DO NOTHING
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

    def _seed_wa_templates(self, cur: Any) -> None:
        now = _utc_now().isoformat()
        for kind, tpl in load_whatsapp_templates().items():
            cur.execute(
                """
                INSERT INTO wa_templates
                    (kind, template_name, category, approval_status, reason, updated_at)
                VALUES (%s, %s, %s, %s, '', %s)
                ON CONFLICT (kind) DO NOTHING
                """,
                (kind, tpl["template_name"], tpl["category"], tpl["approval_status"], now),
            )

    @staticmethod
    def _phone_digits(phone: str) -> str:
        return "".join(ch for ch in phone if ch.isdigit())[-10:]

    def ping(self) -> bool:
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
            return True
        except Exception:
            return False

    def save_case(self, case: CaseOutput) -> None:
        now = _utc_now().isoformat()
        farmer_id = case.farmer.chosen_id if case.farmer else None
        variety_code = case.variety.chosen_id if case.variety else None
        intent = case.voice.intent if case.voice else None
        net_payable = str(case.settlement.net_payable) if case.settlement else None
        payload_json = case.model_dump_json()

        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO cases (
                        id, created_at, updated_at, status, sender_phone,
                        farmer_id, variety_code, intent, rules_version, net_payable, slip_image_url, output_json
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT(id) DO UPDATE SET
                        updated_at=EXCLUDED.updated_at,
                        status=EXCLUDED.status,
                        sender_phone=EXCLUDED.sender_phone,
                        farmer_id=EXCLUDED.farmer_id,
                        variety_code=EXCLUDED.variety_code,
                        intent=EXCLUDED.intent,
                        rules_version=EXCLUDED.rules_version,
                        net_payable=EXCLUDED.net_payable,
                        slip_image_url=EXCLUDED.slip_image_url,
                        output_json=EXCLUDED.output_json
                    """,
                    (
                        case.case_id,
                        now,
                        now,
                        case.status.value,
                        case.sender_phone,
                        farmer_id,
                        variety_code,
                        intent,
                        case.rules_version,
                        net_payable,
                        case.slip_image_url,
                        payload_json,
                    ),
                )
            conn.commit()

    def append_event(self, case_id: str, node: str, kind: str, data: dict[str, Any]) -> None:
        now = _utc_now().isoformat()
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO case_events (case_id, ts, node, kind, data_json) VALUES (%s, %s, %s, %s, %s)",
                    (case_id, now, node, kind, json.dumps(data, ensure_ascii=False, default=str)),
                )
            conn.commit()

    def get_case(self, case_id: str) -> CaseOutput | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT output_json FROM cases WHERE id = %s", (case_id,))
                row = cur.fetchone()
                return CaseOutput.model_validate_json(row["output_json"]) if row else None

    def get_events(self, case_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, case_id, ts, node, kind, data_json FROM case_events WHERE case_id = %s ORDER BY id ASC",
                    (case_id,),
                )
                return [
                    {
                        "id": r["id"],
                        "case_id": r["case_id"],
                        "ts": r["ts"],
                        "node": r["node"],
                        "kind": r["kind"],
                        "data": json.loads(r["data_json"]),
                    }
                    for r in cur.fetchall()
                ]

    def list_cases(self, status: str | None = None, limit: int = 200, offset: int = 0) -> list[CaseOutput]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                if status and status != "ALL":
                    cur.execute(
                        "SELECT output_json FROM cases WHERE status = %s ORDER BY created_at DESC LIMIT %s OFFSET %s",
                        (status, limit, offset),
                    )
                else:
                    cur.execute(
                        "SELECT output_json FROM cases ORDER BY created_at DESC LIMIT %s OFFSET %s",
                        (limit, offset),
                    )
                return [CaseOutput.model_validate_json(r["output_json"]) for r in cur.fetchall()]

    def list_farmer_cases(self, farmer_id: str, statuses: tuple[str, ...]) -> list[CaseOutput]:
        if not statuses:
            return []
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT output_json FROM cases WHERE farmer_id = %s AND status = ANY(%s) ORDER BY updated_at DESC",
                    (farmer_id, list(statuses)),
                )
                return [CaseOutput.model_validate_json(r["output_json"]) for r in cur.fetchall()]

    def list_open_advances(self, farmer_id: str) -> list[AdvanceRow]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT advance_id, farmer_id, date, principal_inr, status, note FROM advances "
                    "WHERE farmer_id = %s AND status = 'open' ORDER BY date ASC, advance_id ASC",
                    (farmer_id,),
                )
                return [
                    AdvanceRow(
                        advance_id=r["advance_id"],
                        farmer_id=r["farmer_id"],
                        date=date.fromisoformat(r["date"]),
                        principal_inr=r2(to_decimal(r["principal_inr"])),
                        status=r["status"],
                        note=r["note"] or "",
                    )
                    for r in cur.fetchall()
                ]

    def get_advances_by_ids(self, adv_ids: list[str]) -> list[AdvanceRow]:
        if not adv_ids:
            return []
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT advance_id, farmer_id, date, principal_inr, status, note FROM advances "
                    "WHERE advance_id = ANY(%s) ORDER BY date ASC, advance_id ASC",
                    (list(adv_ids),),
                )
                return [
                    AdvanceRow(
                        advance_id=r["advance_id"],
                        farmer_id=r["farmer_id"],
                        date=date.fromisoformat(r["date"]),
                        principal_inr=r2(to_decimal(r["principal_inr"])),
                        status=r["status"],
                        note=r["note"] or "",
                    )
                    for r in cur.fetchall()
                ]

    def find_latest_needs_info_case(self, sender_phone: str) -> CaseOutput | None:
        digits = self._phone_digits(sender_phone)
        if not digits:
            return None
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT sender_phone, output_json FROM cases WHERE status = 'NEEDS_INFO' ORDER BY updated_at DESC LIMIT 20"
                )
                for r in cur.fetchall():
                    if self._phone_digits(r["sender_phone"]) == digits:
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
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT status, output_json FROM cases WHERE id = %s FOR UPDATE", (case_id,))
                    row = cur.fetchone()
                    if row is None:
                        conn.rollback()
                        raise NotFoundError(case_id)

                    cur.execute(
                        "UPDATE cases SET status='PAID', updated_at=%s WHERE id=%s AND status='PENDING_APPROVAL'",
                        (now_iso, case_id),
                    )
                    if cur.rowcount != 1:
                        conn.rollback()
                        raise ConflictError(f"Case {case_id} is in status {row['status']}, expected PENDING_APPROVAL")

                    case = CaseOutput.model_validate_json(row["output_json"])
                    recovered_adv_ids: list[str] = []
                    rollover_updates: dict[str, str] = {}
                    if case.settlement is not None:
                        adv_lines = [
                            (line.rule_id.replace("ADV_PRINCIPAL_", ""), r2(line.amount))
                            for line in case.settlement.lines
                            if line.rule_id.startswith("ADV_PRINCIPAL_") and line.amount > Decimal("0.00")
                        ]
                        for adv_id, rec_amt in adv_lines:
                            cur.execute(
                                "SELECT principal_inr, note FROM advances WHERE advance_id=%s AND status='open' FOR UPDATE",
                                (adv_id,),
                            )
                            adv_row = cur.fetchone()
                            if adv_row is None:
                                conn.rollback()
                                raise ConflictError(
                                    f"Advance {adv_id} is no longer open (already recovered); re-resolve {case_id} before paying"
                                )
                            orig_principal = r2(to_decimal(adv_row["principal_inr"]))
                            if rec_amt < orig_principal:
                                rem_principal = r2(orig_principal - rec_amt)
                                prev_note = (adv_row["note"] or "").strip()
                                suffix = f"Partial ₹{rec_amt} recovered on {case_id}"
                                merged = f"{prev_note} | {suffix}" if prev_note else suffix
                                cur.execute(
                                    "UPDATE advances SET principal_inr=%s, note=%s WHERE advance_id=%s AND status='open'",
                                    (str(rem_principal), merged, adv_id),
                                )
                                rollover_updates[adv_id] = str(rem_principal)
                            else:
                                cur.execute(
                                    "UPDATE advances SET status='recovered', recovered_case_id=%s, recovered_at=%s WHERE advance_id=%s AND status='open'",
                                    (case_id, now_iso, adv_id),
                                )
                                recovered_adv_ids.append(adv_id)

                    tx_id = pay_fn(case)
                    cur.execute(
                        "INSERT INTO approvals (id, case_id, decision, decided_by, note, tx_id, ts) VALUES (%s, %s, 'approve', %s, %s, %s, %s)",
                        (f"APR-{case_id}", case_id, decided_by, note, tx_id, now_iso),
                    )
                    updated_messages: list[Message] = [
                        m.model_copy(update={"state": "sent"})
                        if m.state == "queued" and m.number_check_ok and (m.guard is None or m.guard.allow)
                        else m
                        for m in case.messages
                    ]
                    updated_messages.append(paid_msg_fn(case, tx_id))

                    case.status = Status.PAID
                    case.approval = ApprovalRecord(decision="approve", decided_by=decided_by, note=note, tx_id=tx_id, ts=now)
                    case.messages = updated_messages

                    cur.execute("UPDATE cases SET output_json = %s WHERE id = %s", (case.model_dump_json(), case_id))
                    cur.execute(
                        "INSERT INTO case_events (case_id, ts, node, kind, data_json) VALUES (%s, %s, %s, %s, %s)",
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
                conn.commit()
                return case
            except Exception:
                conn.rollback()
                raise

    def reject_case(self, case_id: str, decided_by: str, note: str) -> CaseOutput:
        now = _utc_now()
        now_iso = now.isoformat()
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT status, output_json FROM cases WHERE id = %s FOR UPDATE", (case_id,))
                    row = cur.fetchone()
                    if row is None:
                        conn.rollback()
                        raise NotFoundError(case_id)
                    cur.execute(
                        "UPDATE cases SET status='REJECTED', updated_at=%s "
                        "WHERE id=%s AND (status='PENDING_APPROVAL' OR (status='HELD' AND intent='advance_request'))",
                        (now_iso, case_id),
                    )
                    if cur.rowcount != 1:
                        conn.rollback()
                        raise ConflictError(f"Case {case_id} is in status {row['status']}, expected PENDING_APPROVAL")

                    case = CaseOutput.model_validate_json(row["output_json"])
                    cur.execute(
                        "INSERT INTO approvals (id, case_id, decision, decided_by, note, tx_id, ts) VALUES (%s, %s, 'reject', %s, %s, NULL, %s)",
                        (f"APR-{case_id}", case_id, decided_by, note, now_iso),
                    )
                    case.status = Status.REJECTED
                    case.approval = ApprovalRecord(decision="reject", decided_by=decided_by, note=note, tx_id=None, ts=now)
                    cur.execute("UPDATE cases SET output_json = %s WHERE id = %s", (case.model_dump_json(), case_id))
                    cur.execute(
                        "INSERT INTO case_events (case_id, ts, node, kind, data_json) VALUES (%s, %s, %s, %s, %s)",
                        (case_id, now_iso, "approval", "REJECTED", json.dumps({"decided_by": decided_by, "note": note})),
                    )
                conn.commit()
                return case
            except Exception:
                conn.rollback()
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
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT status, output_json FROM cases WHERE id = %s FOR UPDATE", (case_id,))
                    row = cur.fetchone()
                    if row is None:
                        conn.rollback()
                        raise NotFoundError(case_id)
                    case = CaseOutput.model_validate_json(row["output_json"])
                    if not (case.farmer and case.farmer.chosen_id and case.farmer.outcome == "accepted"):
                        conn.rollback()
                        raise ConflictError(f"Case {case_id} has no accepted farmer match to issue advance against")
                    if not (case.voice and case.voice.intent == "advance_request"):
                        conn.rollback()
                        raise ConflictError(f"Case {case_id} is not an advance_request inquiry")

                    cur.execute(
                        "UPDATE cases SET status='PAID', updated_at=%s WHERE id=%s AND status='HELD'",
                        (now_iso, case_id),
                    )
                    if cur.rowcount != 1:
                        conn.rollback()
                        raise ConflictError(f"Case {case_id} is in status {row['status']}, expected HELD advance inquiry")

                    farmer_id = case.farmer.chosen_id
                    adv_id = f"A-{case_id[-6:]}"
                    cur.execute("SELECT 1 FROM advances WHERE advance_id = %s", (adv_id,))
                    if cur.fetchone() is not None:
                        adv_id = f"A-{now.strftime('%H%M%S')}"
                    adv_note = note.strip() or f"Advance issued via {case_id}"
                    cur.execute(
                        "INSERT INTO advances (advance_id, farmer_id, date, principal_inr, status, note, recovered_case_id, recovered_at) "
                        "VALUES (%s, %s, %s, %s, 'open', %s, NULL, NULL)",
                        (adv_id, farmer_id, issue_date.isoformat(), str(amt), adv_note),
                    )
                    cur.execute("SELECT principal_inr FROM advances WHERE farmer_id = %s AND status = 'open'", (farmer_id,))
                    open_total = sum((r2(to_decimal(r["principal_inr"])) for r in cur.fetchall()), Decimal("0.00"))
                    adv_row = AdvanceRow(
                        advance_id=adv_id,
                        farmer_id=farmer_id,
                        date=issue_date,
                        principal_inr=amt,
                        status="open",
                        note=adv_note,
                    )
                    tx_id = pay_fn(case, amt)
                    cur.execute(
                        "INSERT INTO approvals (id, case_id, decision, decided_by, note, tx_id, ts) VALUES (%s, %s, 'approve', %s, %s, %s, %s)",
                        (f"APR-{case_id}", case_id, decided_by, adv_note, tx_id, now_iso),
                    )
                    issued_msg = issued_msg_fn(case, adv_row, amt, open_total, tx_id)
                    case.status = Status.PAID
                    case.approval = ApprovalRecord(decision="approve", decided_by=decided_by, note=adv_note, tx_id=tx_id, ts=now)
                    case.messages = list(case.messages) + [issued_msg]
                    cur.execute("UPDATE cases SET output_json = %s WHERE id = %s", (case.model_dump_json(), case_id))
                    cur.execute(
                        "INSERT INTO case_events (case_id, ts, node, kind, data_json) VALUES (%s, %s, %s, %s, %s)",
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
                conn.commit()
                return adv_row, case
            except Exception:
                conn.rollback()
                raise

    def get_dedup_case(self, msg_id: str) -> str | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT case_id FROM inbound_dedup WHERE msg_id = %s", (msg_id,))
                row = cur.fetchone()
                return str(row["case_id"]) if row else None

    def record_inbound_dedup(self, msg_id: str, case_id: str, sender_phone: str) -> None:
        now = _utc_now().isoformat()
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO inbound_dedup (msg_id, case_id, sender_phone, ts) VALUES (%s, %s, %s, %s) ON CONFLICT (msg_id) DO NOTHING",
                    (msg_id, case_id, sender_phone, now),
                )
            conn.commit()

    def touch_wa_window(self, sender_phone: str, inbound_at: datetime | None = None) -> None:
        digits = self._phone_digits(sender_phone)
        if not digits:
            return
        ts = (inbound_at or _utc_now()).isoformat()
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO wa_customer_windows (phone_digits, last_inbound_at) VALUES (%s, %s) "
                    "ON CONFLICT (phone_digits) DO UPDATE SET last_inbound_at = EXCLUDED.last_inbound_at",
                    (digits, ts),
                )
            conn.commit()

    def is_within_wa_window(self, sender_phone: str, hours: int = 24) -> bool:
        digits = self._phone_digits(sender_phone)
        if not digits:
            return False
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT last_inbound_at FROM wa_customer_windows WHERE phone_digits = %s", (digits,))
                row = cur.fetchone()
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
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT kind, template_name, category, approval_status, reason, updated_at FROM wa_templates ORDER BY kind ASC"
                )
                return [dict(r) for r in cur.fetchall()]

    def get_wa_template(self, kind: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT kind, template_name, category, approval_status, reason, updated_at FROM wa_templates WHERE kind = %s",
                    (kind,),
                )
                row = cur.fetchone()
                return dict(row) if row else None

    def set_wa_template_status(self, kind_or_name: str, approval_status: str, reason: str = "") -> dict[str, Any]:
        status_clean = approval_status.strip().upper()
        if status_clean not in {"APPROVED", "PENDING", "REJECTED"}:
            raise ValueError(f"Unsupported approval_status: {approval_status}")
        now = _utc_now().isoformat()
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE wa_templates SET approval_status = %s, reason = %s, updated_at = %s "
                        "WHERE kind = %s OR template_name = %s",
                        (status_clean, reason, now, kind_or_name, kind_or_name),
                    )
                    if cur.rowcount == 0:
                        conn.rollback()
                        raise NotFoundError(kind_or_name)
                    cur.execute(
                        "SELECT kind, template_name, category, approval_status, reason, updated_at "
                        "FROM wa_templates WHERE kind = %s OR template_name = %s",
                        (kind_or_name, kind_or_name),
                    )
                    row = cur.fetchone()
                conn.commit()
                return dict(row)
            except Exception:
                conn.rollback()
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
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO wa_outbox (case_id, recipient, kind, external_msg_id, mode, status, template_name, template_status, error, ts) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (case_id, recipient, kind, external_msg_id, mode, status, template_name, template_status, error, now),
                )
            conn.commit()

    def apply_wa_status_update(self, external_msg_id: str, status: str, error: str | None = None) -> str | None:
        now = _utc_now().isoformat()
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT case_id FROM wa_outbox WHERE external_msg_id = %s ORDER BY id DESC LIMIT 1",
                        (external_msg_id,),
                    )
                    row = cur.fetchone()
                    if row is None:
                        conn.commit()
                        return None
                    case_id = str(row["case_id"])
                    cur.execute(
                        "UPDATE wa_outbox SET status = %s, error = %s WHERE external_msg_id = %s",
                        (status, error, external_msg_id),
                    )
                    cur.execute("SELECT output_json FROM cases WHERE id = %s FOR UPDATE", (case_id,))
                    c_row = cur.fetchone()
                    if c_row is not None:
                        case = CaseOutput.model_validate_json(c_row["output_json"])
                        case.messages = [
                            m.model_copy(update={"delivery_status": status, "delivery_error": error})
                            if m.external_msg_id == external_msg_id
                            else m
                            for m in case.messages
                        ]
                        cur.execute(
                            "UPDATE cases SET output_json = %s, updated_at = %s WHERE id = %s",
                            (case.model_dump_json(), now, case_id),
                        )
                conn.commit()
                return case_id
            except Exception:
                conn.rollback()
                raise

    def reset(self) -> None:
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM approvals")
                    cur.execute("DELETE FROM case_events")
                    cur.execute("DELETE FROM wa_outbox")
                    cur.execute("DELETE FROM cases")
                    cur.execute("DELETE FROM advances")
                    cur.execute("DELETE FROM inbound_dedup")
                    cur.execute("DELETE FROM wa_customer_windows")
                    cur.execute("DELETE FROM wa_templates")
                    self._seed_advances(cur)
                    self._seed_wa_templates(cur)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
