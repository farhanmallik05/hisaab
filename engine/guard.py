from __future__ import annotations

from engine.schemas import GuardResult
from engine.sie import guard_text


def check_guard(text: str, context: str = "farmer mandi settlement message") -> GuardResult:
    """Run Qwen3Guard-Gen-4B on outbound text and return typed GuardResult."""
    res = guard_text(text, context=context)
    return GuardResult(
        model=res["model"],
        verdict=res["verdict"],
        allow=bool(res["allow"]),
        raw=str(res.get("raw", "")),
    )
