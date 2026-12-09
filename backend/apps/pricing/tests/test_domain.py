import unittest
from decimal import Decimal

from apps.common.fees import FeeKind, FeeRule
from apps.pricing.domain import (BaggagePolicy, Certainty, LineType, PassengerSelection, PriceLine, build_quote)


def policy(kg_price="8.00", certainty=Certainty.CONFIRMED):
    return BaggagePolicy(cabin_bag_kg=7, checked_pieces_included=1, checked_kg_per_piece=23,
                         extra_kg_price=None if kg_price is None else Decimal(kg_price),
                         extra_piece_price=Decimal("40.00"), extra_price_certainty=certainty)


class QuoteTests(unittest.TestCase):
    def test_two_passengers_with_fixed_service_fee_and_percent_payment_fee(self):
        quote = build_quote(
            currency="USD", base_fare_per_passenger="100.00", taxes_per_passenger="20.00",
            baggage_policy=policy(), selections=[PassengerSelection(), PassengerSelection()],
            service_fee_rule=FeeRule("svc", FeeKind.FIXED_PER_PASSENGER, "5"),
            payment_fee_rule=FeeRule("pay", FeeKind.PERCENT, "2.5"),
        )
        # (100 + 20) * 2 = 240; service 10 -> 250; payment 2.5% of 250 = 6.25
        self.assertEqual(quote.total, Decimal("256.25"))
        self.assertEqual(quote.confirmed_total, Decimal("256.25"))
        self.assertEqual(quote.estimated_total, Decimal("0.00"))
        self.assertTrue(quote.is_complete)
        self.assertEqual(len(quote.lines), 6)

    def test_confirmed_extra_baggage(self):
        quote = build_quote(currency="USD", base_fare_per_passenger="100", taxes_per_passenger="20",
                            baggage_policy=policy(), selections=[PassengerSelection(extra_kg=10, extra_pieces=1)])
        self.assertEqual(quote.total, Decimal("240.00"))     # 120 + 80 + 40
        self.assertEqual({l.line_type for l in quote.lines}, {LineType.BASE_FARE, LineType.TAXES, LineType.EXTRA_BAGGAGE})

    def test_estimated_baggage_makes_percent_fee_estimated_and_splits_totals(self):
        quote = build_quote(currency="USD", base_fare_per_passenger="100", taxes_per_passenger="20",
                            baggage_policy=policy(certainty=Certainty.ESTIMATED),
                            selections=[PassengerSelection(extra_kg=10)],
                            service_fee_rule=FeeRule("svc", FeeKind.PERCENT, "5"))
        fee = [l for l in quote.lines if l.line_type is LineType.SERVICE_FEE][0]
        self.assertEqual(fee.amount, Decimal("10.00"))        # 5% of 200
        self.assertIs(fee.certainty, Certainty.ESTIMATED)
        self.assertEqual(quote.confirmed_total, Decimal("120.00"))
        self.assertEqual(quote.estimated_total, Decimal("90.00"))
        self.assertEqual(quote.total, Decimal("210.00"))

    def test_fixed_fee_stays_confirmed_even_with_estimated_lines(self):
        quote = build_quote(currency="USD", base_fare_per_passenger="100", taxes_per_passenger="20",
                            baggage_policy=policy(certainty=Certainty.ESTIMATED),
                            selections=[PassengerSelection(extra_kg=1)],
                            service_fee_rule=FeeRule("svc", FeeKind.FIXED_PER_BOOKING, "9"))
        fee = [l for l in quote.lines if l.line_type is LineType.SERVICE_FEE][0]
        self.assertIs(fee.certainty, Certainty.CONFIRMED)

    def test_unavailable_baggage_price_is_shown_but_not_summed(self):
        quote = build_quote(currency="USD", base_fare_per_passenger="100", taxes_per_passenger="20",
                            baggage_policy=policy(kg_price=None), selections=[PassengerSelection(extra_kg=5)],
                            service_fee_rule=FeeRule("svc", FeeKind.PERCENT, "5"))
        self.assertFalse(quote.is_complete)
        self.assertEqual(len(quote.unavailable_lines), 1)
        self.assertIsNone(quote.unavailable_lines[0].amount)
        fee = [l for l in quote.lines if l.line_type is LineType.SERVICE_FEE][0]
        self.assertEqual(fee.amount, Decimal("6.00"))
        self.assertIs(fee.certainty, Certainty.ESTIMATED)     # computed on incomplete data
        self.assertEqual(quote.total, Decimal("126.00"))

    def test_rounding_uses_cents(self):
        quote = build_quote(currency="EUR", base_fare_per_passenger="33.33", taxes_per_passenger="0",
                            baggage_policy=policy(), selections=[PassengerSelection()],
                            payment_fee_rule=FeeRule("pay", FeeKind.PERCENT, "3"))
        self.assertEqual(quote.total, Decimal("34.33"))        # 33.33 + 1.00 (0.9999 rounds up)

    def test_validation(self):
        base = dict(currency="USD", base_fare_per_passenger="1", taxes_per_passenger="1", baggage_policy=policy())
        with self.assertRaises(ValueError):
            build_quote(selections=[], **base)
        with self.assertRaises(ValueError):
            build_quote(**{**base, "currency": "usd"}, selections=[PassengerSelection()])
        with self.assertRaises(ValueError):
            build_quote(**{**base, "base_fare_per_passenger": "-1"}, selections=[PassengerSelection()])
        with self.assertRaises(ValueError):
            PassengerSelection(extra_kg=-1)
        with self.assertRaises(ValueError):
            PriceLine(LineType.TAXES, "x", None, Certainty.CONFIRMED)
        with self.assertRaises(ValueError):
            PriceLine(LineType.TAXES, "x", Decimal("1.00"), Certainty.UNAVAILABLE)
        with self.assertRaises(TypeError):
            build_quote(**{**base, "base_fare_per_passenger": 10.5}, selections=[PassengerSelection()])


if __name__ == "__main__":
    unittest.main()
