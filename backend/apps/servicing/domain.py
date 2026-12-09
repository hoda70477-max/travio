"""Cancellation eligibility, refund estimation and fare differences (pure Python).

Refund model (from the project brief):

    Net Refund = Base Fare - (Airline Penalty + Platform Fee) + Unused Taxes

ASSUMPTIONS (confirm with the project owner):
  * The net refund is floored at 0.00. Any shortfall is reported separately.
  * An airline-initiated cancellation waives the airline penalty and the
    platform fee.
All policies handled here are SIMULATED, never real airline policies.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional, Sequence

from apps.bookings.domain import BookingStatus
from apps.common.fees import FeeKind, FeeRule
from apps.common.money import ZERO, as_decimal, percent_of, to_money

DISCLAIMER = "Estimate based on simulated airline policies. It is not a real airline or refund decision."


class InitiatedBy(str, Enum):
    PASSENGER = "PASSENGER"
    AIRLINE = "AIRLINE"
    ADMIN = "ADMIN"      # on behalf of a passenger: normal penalties apply


class PenaltyKind(str, Enum):
    FIXED = "FIXED"       # fixed amount per booking
    PERCENT = "PERCENT"   # percent of the base fare


class CancellationNotAllowed(Exception):
    pass


@dataclass(frozen=True)
class PenaltyTier:
    """Applies when the departure is at least ``min_hours_before_departure`` hours away."""
    min_hours_before_departure: int
    kind: PenaltyKind
    value: Decimal

    def __post_init__(self) -> None:
        value = as_decimal(self.value)
        if value < 0 or self.min_hours_before_departure < 0:
            raise ValueError("Penalty tier values cannot be negative.")
        object.__setattr__(self, "value", value)


@dataclass(frozen=True)
class CancellationPolicy:
    tiers: tuple
    refundable: bool = True
    is_simulated: bool = True

    def __post_init__(self) -> None:
        hours = [t.min_hours_before_departure for t in self.tiers]
        if len(hours) != len(set(hours)):
            raise ValueError("Two penalty tiers have the same threshold.")
        object.__setattr__(self, "tiers", tuple(self.tiers))

    def tier_for(self, hours_before_departure: int) -> Optional[PenaltyTier]:
        eligible = [t for t in self.tiers if hours_before_departure >= t.min_hours_before_departure]
        return max(eligible, key=lambda t: t.min_hours_before_departure) if eligible else None


@dataclass(frozen=True)
class RefundEstimate:
    initiated_by: InitiatedBy
    base_fare: Decimal
    airline_penalty: Decimal
    platform_fee: Decimal
    unused_taxes: Decimal
    net_refund: Decimal
    uncovered_charges: Decimal     # charges that exceeded the refundable amount (net floored at 0)
    hours_before_departure: int
    applied_tier: Optional[PenaltyTier]
    is_simulated: bool
    disclaimer: str = DISCLAIMER

    def explain(self) -> list:
        lines = [
            f"Base fare: {self.base_fare}",
            f"Airline penalty: -{self.airline_penalty}",
            f"Platform fee: -{self.platform_fee}",
            f"Unused taxes: +{self.unused_taxes}",
            f"Net refund: {self.net_refund}",
        ]
        if self.uncovered_charges > ZERO:
            lines.append(f"Charges exceed the refundable amount by {self.uncovered_charges}; "
                         "the net refund cannot be below 0.00.")
        return lines


def _require_aware(value: datetime, name: str) -> None:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise ValueError(f"{name} must be timezone-aware.")


def check_cancellation_eligibility(*, booking_status: BookingStatus, departure_at: datetime,
                                   now: datetime, initiated_by: InitiatedBy) -> None:
    _require_aware(departure_at, "departure_at")
    _require_aware(now, "now")
    if initiated_by is InitiatedBy.AIRLINE:
        allowed = {BookingStatus.CONFIRMED, BookingStatus.DISRUPTED}
    else:
        allowed = {BookingStatus.CONFIRMED}
    if booking_status not in allowed:
        raise CancellationNotAllowed(f"A booking with status {booking_status.value} cannot be cancelled this way.")
    if initiated_by is not InitiatedBy.AIRLINE and departure_at <= now:
        raise CancellationNotAllowed("The flight has already departed.")


def _tier_penalty(tier: PenaltyTier, base_fare: Decimal) -> Decimal:
    amount = percent_of(base_fare, tier.value) if tier.kind is PenaltyKind.PERCENT else to_money(tier.value)
    return min(amount, base_fare)    # a penalty never exceeds the base fare


def _platform_fee(rule: Optional[FeeRule], base_fare: Decimal) -> Decimal:
    if rule is None:
        return ZERO
    if rule.kind is FeeKind.PERCENT:
        return percent_of(base_fare, rule.value)
    if rule.kind is FeeKind.FIXED_PER_BOOKING:
        return to_money(rule.value)
    raise ValueError("The platform cancellation fee must be PERCENT or FIXED_PER_BOOKING.")


def estimate_refund(*, base_fare: object, taxes: object, policy: CancellationPolicy,
                    platform_fee_rule: Optional[FeeRule], departure_at: datetime, now: datetime,
                    initiated_by: InitiatedBy) -> RefundEstimate:
    _require_aware(departure_at, "departure_at")
    _require_aware(now, "now")
    base, unused_taxes = to_money(base_fare), to_money(taxes)
    if base < 0 or unused_taxes < 0:
        raise ValueError("Base fare and taxes cannot be negative.")
    hours = math.floor((departure_at - now).total_seconds() / 3600)

    tier: Optional[PenaltyTier] = None
    if initiated_by is InitiatedBy.AIRLINE:
        penalty, fee = ZERO, ZERO
    else:
        if not policy.refundable:
            penalty = base
        else:
            tier = policy.tier_for(hours)
            penalty = base if tier is None else _tier_penalty(tier, base)   # too close to departure: forfeited
        fee = _platform_fee(platform_fee_rule, base)

    raw = base - (penalty + fee) + unused_taxes
    return RefundEstimate(
        initiated_by=initiated_by, base_fare=base, airline_penalty=penalty, platform_fee=fee,
        unused_taxes=unused_taxes, net_refund=max(raw, ZERO), uncovered_charges=max(-raw, ZERO),
        hours_before_departure=hours, applied_tier=tier, is_simulated=policy.is_simulated,
    )


@dataclass(frozen=True)
class FareDifference:
    amount_due: Decimal    # the passenger must pay this
    credit: Decimal        # the passenger is owed this


def compute_fare_difference(*, paid_total: object, new_total: object, waive_increase: bool) -> FareDifference:
    """Rebooking: compare what was paid with the new itinerary's total.

    ``waive_increase`` is a configurable simulated airline policy (e.g. True
    when the airline cancelled the original flight).
    """
    paid, new = to_money(paid_total), to_money(new_total)
    if new > paid:
        return FareDifference(amount_due=ZERO if waive_increase else new - paid, credit=ZERO)
    return FareDifference(amount_due=ZERO, credit=paid - new)
