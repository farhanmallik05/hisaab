from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Union

DecimalLike = Union[Decimal, int, str]

_TWO_PLACES = Decimal("0.01")


def to_decimal(val: DecimalLike) -> Decimal:
    """Convert int/str/Decimal into Decimal without ever passing through float."""
    if isinstance(val, Decimal):
        return val
    if isinstance(val, float):
        raise TypeError("float is forbidden in monetary calculations; pass Decimal or str")
    return Decimal(str(val))


def r2(val: DecimalLike) -> Decimal:
    """Round to 2 decimal places using ROUND_HALF_UP."""
    return to_decimal(val).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def fmt_inr(val: DecimalLike) -> str:
    """Format Decimal with Indian digit grouping (e.g., 1,18,351.70, -7,691.50)."""
    d = r2(val)
    sign = "-" if d < 0 else ""
    d_abs = abs(d)
    whole, frac = f"{d_abs:.2f}".split(".")
    if len(whole) <= 3:
        grouped = whole
    else:
        last3 = whole[-3:]
        rest = whole[:-3]
        parts: list[str] = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        grouped = ",".join(reversed(parts)) + "," + last3
    return f"{sign}{grouped}.{frac}"
