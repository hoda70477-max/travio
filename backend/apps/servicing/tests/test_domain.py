import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from apps.bookings.domain import BookingStatus
from apps.common.fees import FeeKind, FeeRule
from apps.servicing.domain import (CancellationNotAllowed, CancellationPolicy, InitiatedBy, PenaltyKind, PenaltyTier,
                                   check_cancellation_eligibility, compute_fare_difference, estimate_refund)

NOW = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)
FEE = FeeRule("platform-cancel", FeeKind.FIXED_PER_BOOKING, "15")
POLICY = CancellationPolicy(tiers=(
    PenaltyTier(72, PenaltyKind.PERCENT, "10"),
    PenaltyTier(24, PenaltyKind.FIXED, "60"),
    PenaltyTier(0, PenaltyKind.PERCENT, "100"),
))


def estimate(hours, *, policy=POLICY, base="200", taxes="40", by=InitiatedBy.PASSENGER, fee=FEE):
    return estimate_refund(base_fare=base, taxes=taxes, policy=policy, platform_fee_rule=fee,
                           departure_at=NOW + timedelta(hours=hours), now=NOW, initiated_by=by)


class RefundFormulaTests(unittest.TestCase):
    def test_early_cancellation_uses_percent_tier(self):
        e = estimate(100)
        self.assertEqual((e.airline_penalty, e.platform_fee, e.unused_taxes), (Decimal("20.00"), Decimal("15.00"), Decimal("40.00")))
        self.assertEqual(e.net_refund, Decimal("205.00"))        # 200 - (20 + 15) + 40
        self.assertEqual(e.uncovered_charges, Decimal("0.00"))
        self.assertTrue(e.is_simulated)
        self.assertIn("simulated", e.disclaimer.lower())

    def test_middle_tier_uses_fixed_penalty(self):
        self.assertEqual(estimate(30).net_refund, Decimal("165.00"))   # 200 - (60 + 15) + 40

    def test_last_minute_tier_forfeits_base_fare_but_returns_taxes_minus_fee(self):
        e = estimate(5)
        self.assertEqual(e.airline_penalty, Decimal("200.00"))
        self.assertEqual(e.net_refund, Decimal("25.00"))               # 200 - 215 + 40

    def test_tier_boundaries(self):
        self.assertEqual(estimate(72).airline_penalty, Decimal("20.00"))
        self.assertEqual(estimate(71).airline_penalty, Decimal("60.00"))
        self.assertEqual(estimate(24).airline_penalty, Decimal("60.00"))
        self.assertEqual(estimate(23).airline_penalty, Decimal("200.00"))

    def test_hours_are_floored(self):
        e = estimate_refund(base_fare="200", taxes="40", policy=POLICY, platform_fee_rule=None,
                            departure_at=NOW + timedelta(hours=100, minutes=30), now=NOW, initiated_by=InitiatedBy.PASSENGER)
        self.assertEqual(e.hours_before_departure, 100)

    def test_net_refund_is_floored_at_zero_and_shortfall_is_reported(self):
        e = estimate(5, taxes="0")                                    # 200 - 215 + 0 = -15
        self.assertEqual(e.net_refund, Decimal("0.00"))
        self.assertEqual(e.uncovered_charges, Decimal("15.00"))
        self.assertTrue(any("cannot be below" in line for line in e.explain()))

    def test_penalty_is_capped_at_base_fare(self):
        policy = CancellationPolicy(tiers=(PenaltyTier(0, PenaltyKind.FIXED, "500"),))
        self.assertEqual(estimate(10, policy=policy).airline_penalty, Decimal("200.00"))

    def test_no_matching_tier_forfeits_base_fare(self):
        policy = CancellationPolicy(tiers=(PenaltyTier(72, PenaltyKind.PERCENT, "10"),))
        e = estimate(10, policy=policy)
        self.assertIsNone(e.applied_tier)
        self.assertEqual(e.airline_penalty, Decimal("200.00"))

    def test_non_refundable_fare(self):
        e = estimate(500, policy=CancellationPolicy(tiers=POLICY.tiers, refundable=False))
        self.assertEqual(e.airline_penalty, Decimal("200.00"))
        self.assertEqual(e.net_refund, Decimal("25.00"))

    def test_percent_platform_fee(self):
        e = estimate(100, fee=FeeRule("p", FeeKind.PERCENT, "5"))
        self.assertEqual(e.platform_fee, Decimal("10.00"))

    def test_per_passenger_platform_fee_is_rejected(self):
        with self.assertRaises(ValueError):
            estimate(100, fee=FeeRule("p", FeeKind.FIXED_PER_PASSENGER, "5"))

    def test_airline_cancellation_waives_penalty_and_fee_even_close_to_departure(self):
        e = estimate(1, by=InitiatedBy.AIRLINE)
        self.assertEqual((e.airline_penalty, e.platform_fee), (Decimal("0.00"), Decimal("0.00")))
        self.assertEqual(e.net_refund, Decimal("240.00"))

    def test_admin_initiated_cancellation_keeps_normal_penalties(self):
        self.assertEqual(estimate(100, by=InitiatedBy.ADMIN).net_refund, Decimal("205.00"))

    def test_input_validation(self):
        with self.assertRaises(ValueError):
            estimate(100, base="-1")
        with self.assertRaises(ValueError):
            estimate_refund(base_fare="1", taxes="1", policy=POLICY, platform_fee_rule=None,
                            departure_at=datetime(2027, 2, 1), now=NOW, initiated_by=InitiatedBy.PASSENGER)
        with self.assertRaises(ValueError):
            CancellationPolicy(tiers=(PenaltyTier(24, PenaltyKind.FIXED, "1"), PenaltyTier(24, PenaltyKind.FIXED, "2")))


class EligibilityTests(unittest.TestCase):
    def check(self, status, hours, by=InitiatedBy.PASSENGER):
        check_cancellation_eligibility(booking_status=status, departure_at=NOW + timedelta(hours=hours), now=NOW, initiated_by=by)

    def test_passenger_can_cancel_confirmed_future_booking(self):
        self.check(BookingStatus.CONFIRMED, 10)

    def test_passenger_cannot_cancel_other_statuses_or_departed_flights(self):
        for status in (BookingStatus.PENDING_PAYMENT, BookingStatus.CANCELLED, BookingStatus.COMPLETED, BookingStatus.DISRUPTED):
            with self.assertRaises(CancellationNotAllowed):
                self.check(status, 10)
        with self.assertRaises(CancellationNotAllowed):
            self.check(BookingStatus.CONFIRMED, -1)

    def test_airline_cancellation_applies_to_confirmed_and_disrupted_bookings(self):
        self.check(BookingStatus.CONFIRMED, 2, InitiatedBy.AIRLINE)
        self.check(BookingStatus.DISRUPTED, 2, InitiatedBy.AIRLINE)
        with self.assertRaises(CancellationNotAllowed):
            self.check(BookingStatus.CANCELLED, 2, InitiatedBy.AIRLINE)


class FareDifferenceTests(unittest.TestCase):
    def test_increase_can_be_waived(self):
        d = compute_fare_difference(paid_total="300", new_total="350", waive_increase=True)
        self.assertEqual((d.amount_due, d.credit), (Decimal("0.00"), Decimal("0.00")))

    def test_increase_is_charged_when_not_waived(self):
        d = compute_fare_difference(paid_total="300", new_total="350", waive_increase=False)
        self.assertEqual((d.amount_due, d.credit), (Decimal("50.00"), Decimal("0.00")))

    def test_cheaper_flight_gives_credit(self):
        d = compute_fare_difference(paid_total="300", new_total="250", waive_increase=True)
        self.assertEqual((d.amount_due, d.credit), (Decimal("0.00"), Decimal("50.00")))


if __name__ == "__main__":
    unittest.main()
