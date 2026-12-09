"""Configurable fee rules shared by pricing (service/payment fees) and servicing (platform fee)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

from apps.common.money import as_decimal, percent_of, to_money


class FeeKind(str, Enum):
    FIXED_PER_PASSENGER = "FIXED_PER_PASSENGER"
    FIXED_PER_BOOKING = "FIXED_PER_BOOKING"
    PERCENT = "PERCENT"


@dataclass(frozen=True)
class FeeRule:
    code: str
    kind: FeeKind
    value: Decimal

    def __post_init__(self) -> None:
        value = as_decimal(self.value)
        if value < 0:
            raise ValueError("Fee value cannot be negative.")
        object.__setattr__(self, "value", value)


def compute_fee(rule: FeeRule, *, percent_base: Decimal, passengers: int) -> Decimal:
    """Amount of ``rule`` for a booking. ``percent_base`` is used by PERCENT rules only."""
    if rule.kind is FeeKind.FIXED_PER_PASSENGER:
        return to_money(rule.value * passengers)
    if rule.kind is FeeKind.FIXED_PER_BOOKING:
        return to_money(rule.value)
    return percent_of(percent_base, rule.value)
