"""Money helpers.

Every monetary amount in TRAVIO is a ``Decimal`` rounded to cents using
ROUND_HALF_UP. ``float`` is rejected on purpose: binary floats cannot
represent most decimal prices exactly, which causes off-by-a-cent bugs.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def as_decimal(value: object) -> Decimal:
    """Convert int/str/Decimal to Decimal without rounding. Rejects float/bool."""
    if isinstance(value, (float, bool)):
        raise TypeError("Use int, str or Decimal for amounts, never float or bool.")
    try:
        result = Decimal(value)  # type: ignore[arg-type]
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid number: {value!r}") from exc
    if not result.is_finite():
        raise ValueError(f"Number must be finite: {value!r}")
    return result


def to_money(value: object) -> Decimal:
    """Convert to a Decimal rounded to cents (ROUND_HALF_UP)."""
    return as_decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def percent_of(amount: object, percent: object) -> Decimal:
    """Return ``percent`` percent of ``amount``, rounded to cents."""
    return to_money(as_decimal(amount) * as_decimal(percent) / Decimal(100))
