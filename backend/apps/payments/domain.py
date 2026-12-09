"""Payment and refund status rules, plus a guard against storing card numbers."""
from __future__ import annotations

import re
from enum import Enum

from apps.common.state_machine import StateMachine


class PaymentStatus(str, Enum):
    INITIATED = "INITIATED"
    PENDING = "PENDING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED"
    REFUNDED = "REFUNDED"


class RefundStatus(str, Enum):
    REQUESTED = "REQUESTED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


P, R = PaymentStatus, RefundStatus
PAYMENT_STATE_MACHINE: StateMachine = StateMachine("payment", {
    P.INITIATED: {P.PENDING, P.SUCCEEDED, P.FAILED},
    P.PENDING: {P.SUCCEEDED, P.FAILED},
    P.SUCCEEDED: {P.PARTIALLY_REFUNDED, P.REFUNDED},
    P.PARTIALLY_REFUNDED: {P.REFUNDED},
    P.FAILED: set(),     # a retry creates a NEW payment attempt
    P.REFUNDED: set(),
})
REFUND_STATE_MACHINE: StateMachine = StateMachine("refund", {
    R.REQUESTED: {R.PROCESSING, R.FAILED},
    R.PROCESSING: {R.COMPLETED, R.FAILED},
    R.FAILED: {R.PROCESSING},    # retry
    R.COMPLETED: set(),
})

_CARD_CANDIDATE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


def _luhn_valid(digits: str) -> bool:
    total = 0
    for position, char in enumerate(reversed(digits)):
        value = int(char)
        if position % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def contains_card_number(text: str) -> bool:
    """True if ``text`` contains something that looks like a payment card number (Luhn-valid, 13-19 digits).

    TRAVIO must never persist card numbers. Free-text fields (notes, audit
    metadata, provider payloads) are screened with this before saving.
    """
    for match in _CARD_CANDIDATE.finditer(text):
        digits = re.sub(r"\D", "", match.group())
        if 13 <= len(digits) <= 19 and _luhn_valid(digits):
            return True
    return False
