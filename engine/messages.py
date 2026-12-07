from __future__ import annotations

import os
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from engine.guard import check_guard
from engine.money import fmt_inr, r2
from engine.numerals_hi import extract_numbers
from engine.schemas import GuardResult, Message, Settlement

_DEV = str.maketrans("०१२३४५६७८९", "0123456789")
_SIGNED_NUM = re.compile(r"(?<!\w)-?\d+(?:\.\d+)?")
_MONEY_BEARING_KINDS = {"SETTLEMENT", "EXPLAIN", "PAID"}

_TEMPLATES_CACHE: dict[str, dict[str, str]] = {}


def load_templates(lang: str) -> dict[str, str]:
    key = "en" if lang == "en" else "hi"
    if key not in _TEMPLATES_CACHE:
        path = Path(f"config/messages_{key}.yaml")
        _TEMPLATES_CACHE[key] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return _TEMPLATES_CACHE[key]


def numbers_in(text: str, *, include_word_numbers: bool = True) -> list[Decimal]:
    cleaned = text.translate(_DEV).replace(",", "")
    digit_nums = [Decimal(x) for x in _SIGNED_NUM.findall(cleaned)]
    if not include_word_numbers:
        return digit_nums
    word_nums = [val for val, _unit, _span in extract_numbers(text)]
    return digit_nums + word_nums


def number_check(
    text: str,
    allowed: set[Decimal],
    required: set[Decimal],
    *,
    include_word_numbers: bool = True,
) -> bool:
    got = numbers_in(text, include_word_numbers=include_word_numbers)
    got_norm = {g.normalize() for g in got}
    allowed_norm = {a.normalize() for a in allowed}
    required_norm = {r.normalize() for r in required}
    return all(g.normalize() in allowed_norm for g in got) and required_norm <= got_norm


def format_lines_block(settlement: Settlement, lang: str) -> str:
    rows: list[str] = []
    for line in settlement.lines:
        label = line.label_en if lang == "en" else line.label_hi
        if line.sign == "-":
            prefix = "-"
        elif line.sign == "+":
            prefix = "+"
        else:
            prefix = "ℹ"
        rows.append(f"  {prefix} [{line.rule_id}] {label} ({line.basis}): ₹{fmt_inr(line.amount)}")
    return "\n".join(rows)


def extract_settlement_number_sets(settlement: Settlement) -> tuple[set[Decimal], set[Decimal]]:
    """Collect allowed and required Decimal numbers from a Settlement for strict number_check."""
    allowed: set[Decimal] = {
        settlement.rate_per_qtl,
        settlement.net_qtl,
        settlement.gross_value,
        settlement.net_payable,
        r2(settlement.gross_value),
        r2(settlement.net_payable),
    }
    required: set[Decimal] = {settlement.net_payable}
    for line in settlement.lines:
        allowed.add(line.amount)
        # Also allow numbers appearing inside line labels/basis (e.g., 2%, 1.5%, 91d, 12.0%, 13.0%)
        for n in numbers_in(f"{line.label_en} {line.label_hi} {line.basis}"):
            allowed.add(n)
    return allowed, required


def render_message(
    *,
    kind: str,
    lang: str,
    params: dict[str, Any],
    allowed_numbers: set[Decimal] | None = None,
    required_numbers: set[Decimal] | None = None,
    requires_approval: bool = False,
    run_guard: bool = True,
    initial_state: str = "sent",
) -> Message:
    """Render deterministic template, verify numbers, and run Qwen3Guard-Gen-4B."""
    templates = load_templates(lang)
    if kind not in templates:
        raise KeyError(f"Unknown message template kind: {kind}")

    text = templates[kind].format(**params).strip()

    use_words = lang != "en"
    if allowed_numbers is not None and required_numbers is not None:
        ctx_nums: set[Decimal] = set()
        for ctx_key in ("slip_no", "slip_date", "tx_id"):
            if ctx_key in params and params[ctx_key] is not None:
                ctx_nums.update(numbers_in(str(params[ctx_key]), include_word_numbers=use_words))
        num_ok = number_check(
            text, allowed_numbers | ctx_nums, required_numbers, include_word_numbers=use_words
        )
    else:
        # Verify template numbers didn't get corrupted relative to params
        param_nums = set(numbers_in(" ".join(str(v) for v in params.values()), include_word_numbers=use_words))
        tmpl_nums = set(numbers_in(templates[kind], include_word_numbers=use_words))
        num_ok = number_check(text, param_nums | tmpl_nums, set(), include_word_numbers=use_words)

    guard_res: GuardResult | None = None
    if run_guard:
        guard_res = check_guard(text)
        guard_ok = guard_res.allow
    else:
        guard_ok = True

    state = initial_state if (num_ok and guard_ok) else "blocked"
    return Message(
        to="munim" if kind == "MUNIM_FLAG" else "farmer",
        lang="en" if lang == "en" else "hi",
        kind=kind,
        text=text,
        requires_approval=requires_approval,
        number_check_ok=num_ok,
        guard=guard_res,
        state=state,
    )
