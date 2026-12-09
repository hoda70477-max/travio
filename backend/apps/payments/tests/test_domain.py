import unittest

from apps.common.state_machine import InvalidTransition
from apps.payments.domain import (PAYMENT_STATE_MACHINE, REFUND_STATE_MACHINE, PaymentStatus, RefundStatus,
                                  contains_card_number)

P, R = PaymentStatus, RefundStatus


class StatusTests(unittest.TestCase):
    def test_payment_paths(self):
        PAYMENT_STATE_MACHINE.ensure(P.INITIATED, P.SUCCEEDED)
        PAYMENT_STATE_MACHINE.ensure(P.PENDING, P.FAILED)
        PAYMENT_STATE_MACHINE.ensure(P.SUCCEEDED, P.PARTIALLY_REFUNDED)
        PAYMENT_STATE_MACHINE.ensure(P.PARTIALLY_REFUNDED, P.REFUNDED)

    def test_failed_payment_is_final_and_cannot_be_refunded(self):
        for target in P:
            with self.assertRaises(InvalidTransition):
                PAYMENT_STATE_MACHINE.ensure(P.FAILED, target)
        with self.assertRaises(InvalidTransition):
            PAYMENT_STATE_MACHINE.ensure(P.PENDING, P.REFUNDED)

    def test_refund_paths(self):
        REFUND_STATE_MACHINE.ensure(R.REQUESTED, R.PROCESSING)
        REFUND_STATE_MACHINE.ensure(R.PROCESSING, R.COMPLETED)
        REFUND_STATE_MACHINE.ensure(R.FAILED, R.PROCESSING)
        with self.assertRaises(InvalidTransition):
            REFUND_STATE_MACHINE.ensure(R.COMPLETED, R.FAILED)

    def test_every_status_is_declared(self):
        self.assertEqual(PAYMENT_STATE_MACHINE.states, frozenset(P))
        self.assertEqual(REFUND_STATE_MACHINE.states, frozenset(R))


class CardGuardTests(unittest.TestCase):
    def test_detects_valid_card_numbers_in_various_formats(self):
        for text in ("4111111111111111", "4111 1111 1111 1111", "pay with 4111-1111-1111-1111 please"):
            self.assertTrue(contains_card_number(text), text)

    def test_ignores_non_card_digits(self):
        for text in ("4111 1111 1111 1112",          # fails the Luhn check
                     "call 0100 123 4567",           # 11 digits
                     "booking ABC234 total 1250.00",
                     "12345678901234567890123"):     # too long to be a card number
            self.assertFalse(contains_card_number(text), text)


if __name__ == "__main__":
    unittest.main()
