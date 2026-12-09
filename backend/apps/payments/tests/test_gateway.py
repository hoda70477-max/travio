import unittest
from decimal import Decimal

from integrations.payments import SimulatedGateway, get_gateway


class SimulatedGatewayTests(unittest.TestCase):
    def setUp(self):
        self.gateway = get_gateway()
        self.amount = Decimal("128.13")

    def test_only_the_simulator_is_available(self):
        self.assertIsInstance(self.gateway, SimulatedGateway)

    def test_charge_outcomes(self):
        ok = self.gateway.charge(amount=self.amount, currency="USD", reference="booking-1", simulate="SUCCESS")
        self.assertTrue(ok.success and ok.reference.startswith("SIM-CH-") and not ok.failure_reason)
        declined = self.gateway.charge(amount=self.amount, currency="USD", reference="b", simulate="DECLINED")
        self.assertFalse(declined.success)
        self.assertIn("simulated", declined.failure_reason.lower())
        error = self.gateway.charge(amount=self.amount, currency="USD", reference="b", simulate="ERROR")
        self.assertFalse(error.success)

    def test_references_are_unique(self):
        refs = {self.gateway.charge(amount=self.amount, currency="USD", reference="b").reference for _ in range(200)}
        self.assertEqual(len(refs), 200)

    def test_refund(self):
        ok = self.gateway.refund(amount=self.amount, currency="USD", original_reference="SIM-CH-1", reference="r")
        self.assertTrue(ok.success and ok.reference.startswith("SIM-RF-"))
        self.assertFalse(self.gateway.refund(amount=self.amount, currency="USD", original_reference="x",
                                             reference="r", simulate="ERROR").success)

    def test_rejects_bad_input(self):
        for kwargs in ({"amount": Decimal("0")}, {"amount": Decimal("-1")}, {"amount": 10.5}, {"currency": "usd"},
                       {"simulate": "MAYBE"}):
            args = dict(amount=self.amount, currency="USD", reference="b", simulate="SUCCESS")
            args.update(kwargs)
            with self.assertRaises(ValueError, msg=str(kwargs)):
                self.gateway.charge(**args)

    def test_card_numbers_are_refused(self):
        with self.assertRaises(ValueError):
            self.gateway.charge(amount=self.amount, currency="USD", reference="pay 4111 1111 1111 1111")
        with self.assertRaises(ValueError):
            self.gateway.refund(amount=self.amount, currency="USD", original_reference="4111111111111111", reference="r")


if __name__ == "__main__":
    unittest.main()
