"""Simulated payment gateway: deterministic, offline, and clearly not real money."""
from __future__ import annotations

import re
import uuid
from decimal import Decimal

from apps.payments.domain import contains_card_number

from .base import GatewayResult

CHARGE_OUTCOMES = ("SUCCESS", "DECLINED", "ERROR")
REFUND_OUTCOMES = ("SUCCESS", "ERROR")


class SimulatedGateway:
    provider = "SIMULATED"

    @staticmethod
    def _validate(amount, currency, *texts):
        if not isinstance(amount, Decimal) or amount <= 0:
            raise ValueError("amount must be a positive Decimal")
        if not re.fullmatch(r"[A-Z]{3}", currency or ""):
            raise ValueError("currency must be a 3-letter uppercase code")
        for text in texts:
            if contains_card_number(text or ""):
                raise ValueError("Card numbers must never be sent to the payment gateway")

    def charge(self, *, amount, currency, reference, simulate="SUCCESS"):
        self._validate(amount, currency, reference)
        if simulate not in CHARGE_OUTCOMES:
            raise ValueError(f"simulate must be one of {CHARGE_OUTCOMES}")
        ref = f"SIM-CH-{uuid.uuid4().hex[:12].upper()}"
        if simulate == "DECLINED":
            return GatewayResult(False, ref, "Card declined (simulated).")
        if simulate == "ERROR":
            return GatewayResult(False, ref, "Gateway temporarily unavailable (simulated).")
        return GatewayResult(True, ref)

    def refund(self, *, amount, currency, original_reference, reference, simulate="SUCCESS"):
        self._validate(amount, currency, reference, original_reference)
        if simulate not in REFUND_OUTCOMES:
            raise ValueError(f"simulate must be one of {REFUND_OUTCOMES}")
        ref = f"SIM-RF-{uuid.uuid4().hex[:12].upper()}"
        if simulate == "ERROR":
            return GatewayResult(False, ref, "Refund could not be processed (simulated).")
        return GatewayResult(True, ref)
