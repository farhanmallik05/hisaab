from __future__ import annotations

import httpx

from engine.schemas import GuardResult
from engine.sie import guard_text


def check_guard(text: str, context: str = "farmer mandi settlement message") -> GuardResult:
    """Run Qwen3Guard-Gen-4B on outbound text, failing closed on SIE unavailability."""
    try:
        res = guard_text(text, context=context)
    except (RuntimeError, httpx.HTTPError, TimeoutError) as exc:
        return GuardResult(
            model="Qwen/Qwen3Guard-Gen-4B",
            verdict="Unparsed",
            allow=False,
            raw=f"DEGRADED_SIE_GUARD_UNAVAILABLE: {str(exc)[:180]}",
        )
    return GuardResult(
        model=res["model"],
        verdict=res["verdict"],
        allow=bool(res["allow"]),
        raw=str(res.get("raw", "")),
    )
