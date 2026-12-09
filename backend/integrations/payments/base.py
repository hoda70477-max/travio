"""Payment gateway port. TRAVIO only ships a SIMULATED implementation.

A real provider may only be added with the project owner's explicit authorisation. Note the
interface deliberately has NO parameters for card numbers, CVV or expiry: raw card data must
never reach TRAVIO's backend or database (a real integration would use hosted fields/tokens).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class GatewayResult:
    success: bool
    reference: str
    failure_reason: str = ""


class PaymentGateway(Protocol):
    def charge(self, *, amount: Decimal, currency: str, reference: str, simulate: str) -> GatewayResult: ...

    def refund(self, *, amount: Decimal, currency: str, original_reference: str, reference: str,
               simulate: str) -> GatewayResult: ...
