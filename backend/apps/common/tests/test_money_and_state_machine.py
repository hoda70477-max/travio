import unittest
from decimal import Decimal

from apps.common.fees import FeeKind, FeeRule, compute_fee
from apps.common.money import percent_of, to_money
from apps.common.state_machine import InvalidTransition, StateMachine


class MoneyTests(unittest.TestCase):
    def test_rounds_half_up_to_cents(self):
        self.assertEqual(to_money("2.675"), Decimal("2.68"))
        self.assertEqual(to_money("2.674"), Decimal("2.67"))
        self.assertEqual(to_money(5), Decimal("5.00"))

    def test_rejects_float_bool_and_garbage(self):
        for bad in (0.1, True):
            with self.assertRaises(TypeError):
                to_money(bad)
        for bad in ("abc", None, "NaN", "Infinity"):
            with self.assertRaises(ValueError):
                to_money(bad)

    def test_percent_of(self):
        self.assertEqual(percent_of("250.00", "2.5"), Decimal("6.25"))
        self.assertEqual(percent_of(Decimal("33.33"), 10), Decimal("3.33"))

    def test_fee_rules(self):
        self.assertEqual(compute_fee(FeeRule("s", FeeKind.FIXED_PER_PASSENGER, "5"), percent_base=Decimal("0"), passengers=3), Decimal("15.00"))
        self.assertEqual(compute_fee(FeeRule("s", FeeKind.FIXED_PER_BOOKING, "7.5"), percent_base=Decimal("0"), passengers=3), Decimal("7.50"))
        self.assertEqual(compute_fee(FeeRule("s", FeeKind.PERCENT, "10"), percent_base=Decimal("99.99"), passengers=3), Decimal("10.00"))
        with self.assertRaises(ValueError):
            FeeRule("bad", FeeKind.PERCENT, "-1")


class StateMachineTests(unittest.TestCase):
    def setUp(self):
        self.machine = StateMachine("demo", {"a": {"b"}, "b": {"c"}, "c": set()})

    def test_allowed_and_blocked(self):
        self.assertTrue(self.machine.can_transition("a", "b"))
        self.assertFalse(self.machine.can_transition("a", "c"))
        self.machine.ensure("b", "c")
        with self.assertRaises(InvalidTransition):
            self.machine.ensure("c", "a")

    def test_terminal_states(self):
        self.assertTrue(self.machine.is_terminal("c"))
        self.assertFalse(self.machine.is_terminal("a"))

    def test_undeclared_target_is_rejected_at_definition(self):
        with self.assertRaises(ValueError):
            StateMachine("broken", {"a": {"zzz"}})


if __name__ == "__main__":
    unittest.main()
