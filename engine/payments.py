from __future__ import annotations

import hashlib
import os
import threading
from decimal import Decimal

_PAID_KEYS: dict[str, str] = {}
_LOCK = threading.Lock()


def pay(case_id: str, amount: Decimal, idempotency_key: str) -> str:
    """Idempotent mock payout gateway (PAYMENTS_MODE=mock)."""
    mode = os.getenv("PAYMENTS_MODE", "mock")
    if mode != "mock":
        raise NotImplementedError(f"Unsupported PAYMENTS_MODE={mode}")
    if amount < 0:
        raise ValueError(f"Cannot execute payout for negative amount: {amount}")
    with _LOCK:
        if idempotency_key in _PAID_KEYS:
            return _PAID_KEYS[idempotency_key]
        digest = hashlib.sha256(f"{case_id}|{amount}|{idempotency_key}".encode()).hexdigest()[:10].upper()
        tx_id = f"TX-{digest}"
        _PAID_KEYS[idempotency_key] = tx_id
        return tx_id


def reset_payments() -> None:
    with _LOCK:
        _PAID_KEYS.clear()
