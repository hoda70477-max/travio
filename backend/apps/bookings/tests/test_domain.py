import unittest

from apps.bookings.domain import (BOOKING_STATE_MACHINE, PNR_ALPHABET, PNR_LENGTH, BookingStatus,
                                  PnrGenerationError, generate_pnr, generate_unique_pnr)
from apps.common.state_machine import InvalidTransition

B = BookingStatus


class PnrTests(unittest.TestCase):
    def test_alphabet_is_unambiguous_and_32_symbols(self):
        self.assertEqual(len(PNR_ALPHABET), 32)
        self.assertEqual(len(set(PNR_ALPHABET)), 32)
        for ambiguous in "IO01":
            self.assertNotIn(ambiguous, PNR_ALPHABET)

    def test_format(self):
        for _ in range(500):
            pnr = generate_pnr()
            self.assertEqual(len(pnr), PNR_LENGTH)
            self.assertTrue(set(pnr) <= set(PNR_ALPHABET))

    def test_deterministic_with_injected_random_source(self):
        self.assertEqual(generate_pnr(lambda n: 0), "AAAAAA")
        self.assertEqual(generate_pnr(lambda n: n - 1), "999999")

    def test_collisions_are_retried(self):
        calls = []

        def exists(candidate):
            calls.append(candidate)
            return len(calls) <= 3

        pnr = generate_unique_pnr(exists)
        self.assertEqual(len(calls), 4)
        self.assertEqual(pnr, calls[-1])

    def test_gives_up_after_max_attempts(self):
        with self.assertRaises(PnrGenerationError):
            generate_unique_pnr(lambda _: True, max_attempts=5)

    def test_reasonable_uniqueness(self):
        self.assertEqual(len({generate_pnr() for _ in range(2000)}), 2000)


class BookingStatusTests(unittest.TestCase):
    def test_happy_path(self):
        for current, target in [(B.PENDING_PAYMENT, B.CONFIRMED), (B.CONFIRMED, B.CANCELLED), (B.CONFIRMED, B.COMPLETED)]:
            BOOKING_STATE_MACHINE.ensure(current, target)

    def test_payment_retry_and_disruption_paths(self):
        BOOKING_STATE_MACHINE.ensure(B.PENDING_PAYMENT, B.PAYMENT_FAILED)
        BOOKING_STATE_MACHINE.ensure(B.PAYMENT_FAILED, B.PENDING_PAYMENT)
        BOOKING_STATE_MACHINE.ensure(B.CONFIRMED, B.DISRUPTED)
        BOOKING_STATE_MACHINE.ensure(B.DISRUPTED, B.CANCELLED)   # passenger takes the refund
        BOOKING_STATE_MACHINE.ensure(B.DISRUPTED, B.CONFIRMED)   # passenger accepts rebooking

    def test_illegal_transitions(self):
        for current, target in [(B.CANCELLED, B.CONFIRMED), (B.PENDING_PAYMENT, B.COMPLETED),
                                (B.EXPIRED, B.PENDING_PAYMENT), (B.PAYMENT_FAILED, B.CONFIRMED)]:
            with self.assertRaises(InvalidTransition):
                BOOKING_STATE_MACHINE.ensure(current, target)

    def test_terminal_states_and_coverage(self):
        self.assertEqual({s for s in B if BOOKING_STATE_MACHINE.is_terminal(s)}, {B.CANCELLED, B.EXPIRED, B.COMPLETED})
        self.assertEqual(BOOKING_STATE_MACHINE.states, frozenset(B))


if __name__ == "__main__":
    unittest.main()


class TicketAndAgeTests(unittest.TestCase):
    def test_ticket_number_format_and_uniqueness(self):
        from apps.bookings.domain import TICKET_PREFIX, generate_ticket_number
        ticket = generate_ticket_number()
        self.assertTrue(ticket.startswith(TICKET_PREFIX))
        self.assertRegex(ticket, r"^TRV-\d{10}$")
        self.assertEqual(generate_ticket_number(lambda n: 7), "TRV-7777777777")
        self.assertEqual(len({generate_ticket_number() for _ in range(500)}), 500)

    def test_passenger_age_edges(self):
        from datetime import date
        from apps.bookings.domain import passenger_age
        self.assertEqual(passenger_age(date(2000, 6, 15), date(2030, 6, 15)), 30)      # birthday today
        self.assertEqual(passenger_age(date(2000, 6, 15), date(2030, 6, 14)), 29)      # day before birthday
        self.assertEqual(passenger_age(date(2000, 2, 29), date(2031, 2, 28)), 30)      # leap-day birthday
        self.assertEqual(passenger_age(date(2000, 2, 29), date(2031, 3, 1)), 31)
        with self.assertRaises(ValueError):
            passenger_age(date(2031, 1, 1), date(2030, 1, 1))
