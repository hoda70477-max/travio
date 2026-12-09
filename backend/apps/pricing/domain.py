"""True-cost pricing engine (pure Python, no Django).

Produces an itemised quote. Every line is flagged CONFIRMED, ESTIMATED or
UNAVAILABLE so the UI never presents a guess as a confirmed price. UNAVAILABLE
lines are shown to the user but are NOT included in totals.

All prices here come from the platform's simulated data unless an adapter
says otherwise; this module never claims a quote is live.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Optional, Sequence

from apps.common.fees import FeeKind, FeeRule, compute_fee
from apps.common.money import ZERO, to_money


class Certainty(str, Enum):
    CONFIRMED = "CONFIRMED"
    ESTIMATED = "ESTIMATED"
    UNAVAILABLE = "UNAVAILABLE"


class LineType(str, Enum):
    BASE_FARE = "BASE_FARE"
    TAXES = "TAXES"
    EXTRA_BAGGAGE = "EXTRA_BAGGAGE"
    SERVICE_FEE = "SERVICE_FEE"
    PAYMENT_FEE = "PAYMENT_FEE"


@dataclass(frozen=True)
class BaggagePolicy:
    cabin_bag_kg: int
    checked_pieces_included: int
    checked_kg_per_piece: int
    extra_kg_price: Optional[Decimal]      # None = airline price not available
    extra_piece_price: Optional[Decimal]   # None = airline price not available
    extra_price_certainty: Certainty = Certainty.CONFIRMED

    def __post_init__(self) -> None:
        if self.extra_price_certainty is Certainty.UNAVAILABLE:
            raise ValueError("Use None prices to express 'unavailable'.")
        for name in ("cabin_bag_kg", "checked_pieces_included", "checked_kg_per_piece"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} cannot be negative.")
        for name in ("extra_kg_price", "extra_piece_price"):
            value = getattr(self, name)
            if value is not None:
                value = to_money(value)
                if value < 0:
                    raise ValueError(f"{name} cannot be negative.")
                object.__setattr__(self, name, value)


@dataclass(frozen=True)
class PassengerSelection:
    extra_kg: int = 0
    extra_pieces: int = 0

    def __post_init__(self) -> None:
        if self.extra_kg < 0 or self.extra_pieces < 0:
            raise ValueError("Extra baggage cannot be negative.")


@dataclass(frozen=True)
class PriceLine:
    line_type: LineType
    description: str
    amount: Optional[Decimal]
    certainty: Certainty
    passenger_index: Optional[int] = None

    def __post_init__(self) -> None:
        if (self.certainty is Certainty.UNAVAILABLE) != (self.amount is None):
            raise ValueError("A line is UNAVAILABLE exactly when its amount is None.")

    @property
    def counts_toward_total(self) -> bool:
        return self.amount is not None


@dataclass(frozen=True)
class Quote:
    currency: str
    lines: tuple

    def _sum(self, certainty: Certainty) -> Decimal:
        return sum((l.amount for l in self.lines if l.certainty is certainty and l.amount is not None), ZERO)

    @property
    def confirmed_total(self) -> Decimal:
        return self._sum(Certainty.CONFIRMED)

    @property
    def estimated_total(self) -> Decimal:
        return self._sum(Certainty.ESTIMATED)

    @property
    def total(self) -> Decimal:
        """Expected total: confirmed + estimated lines. Unavailable lines are excluded."""
        return self.confirmed_total + self.estimated_total

    @property
    def unavailable_lines(self) -> tuple:
        return tuple(l for l in self.lines if l.certainty is Certainty.UNAVAILABLE)

    @property
    def is_complete(self) -> bool:
        """False when some fee is unknown, so the total may be understated."""
        return not self.unavailable_lines


def _baggage_lines(policy: BaggagePolicy, selection: PassengerSelection, index: int) -> list:
    lines = []
    for quantity, unit, price, label in (
        (selection.extra_kg, "kg", policy.extra_kg_price, "Extra baggage weight"),
        (selection.extra_pieces, "piece(s)", policy.extra_piece_price, "Extra baggage pieces"),
    ):
        if quantity == 0:
            continue
        description = f"{label}: {quantity} {unit}"
        if price is None:
            lines.append(PriceLine(LineType.EXTRA_BAGGAGE, description + " (price not available)",
                                   None, Certainty.UNAVAILABLE, index))
        else:
            lines.append(PriceLine(LineType.EXTRA_BAGGAGE, description,
                                   to_money(price * quantity), policy.extra_price_certainty, index))
    return lines


def _fee_line(line_type: LineType, description: str, rule: FeeRule, lines: Sequence[PriceLine],
              passengers: int) -> PriceLine:
    counted = [l for l in lines if l.amount is not None]
    base = sum((l.amount for l in counted), ZERO)
    amount = compute_fee(rule, percent_base=base, passengers=passengers)
    certainty = Certainty.CONFIRMED
    if rule.kind is FeeKind.PERCENT and any(
        l.certainty in (Certainty.ESTIMATED, Certainty.UNAVAILABLE) for l in lines
    ):
        # A percentage of something uncertain is itself uncertain.
        certainty = Certainty.ESTIMATED
    return PriceLine(line_type, description, amount, certainty)


def build_quote(
    *,
    currency: str,
    base_fare_per_passenger: object,
    taxes_per_passenger: object,
    baggage_policy: BaggagePolicy,
    selections: Sequence[PassengerSelection],
    service_fee_rule: Optional[FeeRule] = None,
    payment_fee_rule: Optional[FeeRule] = None,
) -> Quote:
    if not re.fullmatch(r"[A-Z]{3}", currency or ""):
        raise ValueError("currency must be a 3-letter uppercase code, e.g. 'USD'.")
    if not selections:
        raise ValueError("At least one passenger is required.")
    base, taxes = to_money(base_fare_per_passenger), to_money(taxes_per_passenger)
    if base < 0 or taxes < 0:
        raise ValueError("Fare and taxes cannot be negative.")

    lines: list = []
    for index, selection in enumerate(selections):
        lines.append(PriceLine(LineType.BASE_FARE, "Base fare", base, Certainty.CONFIRMED, index))
        lines.append(PriceLine(LineType.TAXES, "Taxes and airport charges", taxes, Certainty.CONFIRMED, index))
        lines.extend(_baggage_lines(baggage_policy, selection, index))
    passengers = len(selections)
    if service_fee_rule is not None:
        lines.append(_fee_line(LineType.SERVICE_FEE, "TRAVIO service fee", service_fee_rule, lines, passengers))
    if payment_fee_rule is not None:
        lines.append(_fee_line(LineType.PAYMENT_FEE, "Payment fee", payment_fee_rule, lines, passengers))
    return Quote(currency=currency, lines=tuple(lines))
