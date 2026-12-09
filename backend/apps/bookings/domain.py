"""Booking rules: status machine and PNR generation (pure Python)."""
from __future__ import annotations

import secrets
from datetime import date
from enum import Enum
from typing import Callable

from apps.common.state_machine import StateMachine


class BookingStatus(str, Enum):
    PENDING_PAYMENT = "PENDING_PAYMENT"
    PAYMENT_FAILED = "PAYMENT_FAILED"
    CONFIRMED = "CONFIRMED"
    DISRUPTED = "DISRUPTED"      # airline cancelled; passenger must choose refund or rebooking
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"
    COMPLETED = "COMPLETED"


B = BookingStatus
BOOKING_STATE_MACHINE: StateMachine = StateMachine("booking", {
    B.PENDING_PAYMENT: {B.CONFIRMED, B.PAYMENT_FAILED, B.EXPIRED, B.CANCELLED},
    B.PAYMENT_FAILED: {B.PENDING_PAYMENT, B.EXPIRED, B.CANCELLED},
    B.CONFIRMED: {B.CANCELLED, B.DISRUPTED, B.COMPLETED},
    B.DISRUPTED: {B.CANCELLED, B.CONFIRMED},   # CONFIRMED again after rebooking
    B.CANCELLED: set(),
    B.EXPIRED: set(),
    B.COMPLETED: set(),
})

# 32 symbols. I, O, 0 and 1 are excluded because they are easily misread.
PNR_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PNR_LENGTH = 6


class PnrGenerationError(RuntimeError):
    pass


def generate_pnr(randbelow: Callable[[int], int] = secrets.randbelow) -> str:
    """Random, hard-to-guess booking reference (uses the ``secrets`` module)."""
    return "".join(PNR_ALPHABET[randbelow(len(PNR_ALPHABET))] for _ in range(PNR_LENGTH))


def generate_unique_pnr(exists: Callable[[str], bool], max_attempts: int = 10,
                        randbelow: Callable[[int], int] = secrets.randbelow) -> str:
    """Generate a PNR that ``exists`` does not already know.

    The database UNIQUE constraint remains the real guarantee; this retry loop
    just avoids surfacing a collision to the user.
    """
    for _ in range(max_attempts):
        candidate = generate_pnr(randbelow)
        if not exists(candidate):
            return candidate
    raise PnrGenerationError(f"Could not generate a unique PNR in {max_attempts} attempts.")


TICKET_PREFIX = "TRV-"      # simulated e-ticket numbers; deliberately not an airline accounting prefix
TICKET_DIGITS = 10


def generate_ticket_number(randbelow: Callable[[int], int] = secrets.randbelow) -> str:
    return TICKET_PREFIX + "".join(str(randbelow(10)) for _ in range(TICKET_DIGITS))


def passenger_age(date_of_birth: date, on: date) -> int:
    """Whole years of age on the date ``on``."""
    if date_of_birth > on:
        raise ValueError("date_of_birth is after the reference date")
    return on.year - date_of_birth.year - ((on.month, on.day) < (date_of_birth.month, date_of_birth.day))
