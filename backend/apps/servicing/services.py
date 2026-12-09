"""Cancellations, refund estimates and airline-initiated disruption."""
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.audit.services import record as audit
from apps.bookings import services as booking_services
from apps.bookings.domain import BookingStatus
from apps.bookings.models import Booking
from apps.common.money import ZERO, to_money
from apps.core.exceptions import Conflict
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.payments import services as payment_services

from . import rules
from .domain import CancellationNotAllowed, InitiatedBy, check_cancellation_eligibility, estimate_refund
from .models import CancellationRequest

B = BookingStatus
NON_REFUNDABLE_NOTE = ("Service, payment and baggage fees are not refunded when you cancel. "
                       "If the airline cancels the flight, everything you paid is refunded.")


def _first_segment(booking):
    return booking.segments.select_related("flight", "fare").order_by("sequence").first()


def build_estimate(booking, initiated_by, now=None):
    """Return ``(RefundEstimate, ancillary_refund, total_refund)`` for a paid booking."""
    now = now or timezone.now()
    segment = _first_segment(booking)
    estimate = estimate_refund(
        base_fare=booking.base_fare_total, taxes=booking.taxes_total,
        policy=rules.cancellation_policy(refundable=segment.fare.is_refundable),
        platform_fee_rule=rules.platform_fee_rule(), departure_at=segment.flight.departure_at, now=now,
        initiated_by=initiated_by,
    )
    ancillary = (booking.total_amount - booking.base_fare_total - booking.taxes_total
                 if initiated_by is InitiatedBy.AIRLINE else ZERO)
    return estimate, ancillary, estimate.net_refund + ancillary


def estimate_for_booking(booking, now=None):
    """What a cancellation would refund right now. Raises Conflict if it is not possible."""
    status = BookingStatus(booking.status)
    if status.value in booking_services.UNPAID:
        return None
    initiator = InitiatedBy.AIRLINE if status is B.DISRUPTED else InitiatedBy.PASSENGER
    now = now or timezone.now()
    try:
        check_cancellation_eligibility(booking_status=status, departure_at=_first_segment(booking).flight.departure_at,
                                       now=now, initiated_by=initiator)
    except CancellationNotAllowed as exc:
        raise Conflict(str(exc)) from exc
    estimate, ancillary, total = build_estimate(booking, initiator, now)
    return {"estimate": estimate, "ancillary_refund": ancillary, "total_refund": total, "initiated_by": initiator}


def estimate_to_dict(info):
    est = info["estimate"]
    return {
        "initiated_by": est.initiated_by.value,
        "base_fare": str(est.base_fare), "airline_penalty": str(est.airline_penalty),
        "platform_fee": str(est.platform_fee), "unused_taxes": str(est.unused_taxes),
        "ancillary_refund": str(info["ancillary_refund"]), "total_refund": str(info["total_refund"]),
        "uncovered_charges": str(est.uncovered_charges), "hours_before_departure": est.hours_before_departure,
        "formula": "Net refund = base fare - (airline penalty + platform fee) + unused taxes",
        "explanation": est.explain(), "note": NON_REFUNDABLE_NOTE,
        "is_simulated": est.is_simulated, "disclaimer": est.disclaimer,
    }


@transaction.atomic
def cancel_booking(*, user, booking_id, reason, expected_total_refund):
    try:
        booking = Booking.objects.select_for_update().get(pk=booking_id, user=user)
    except Booking.DoesNotExist as exc:
        raise NotFound("Booking not found.") from exc
    status = BookingStatus(booking.status)

    if status.value in booking_services.UNPAID:                       # nothing was paid: just release the seats
        booking_services.record_status(booking, B.CANCELLED, reason=reason or "Cancelled by passenger", actor=user)
        booking_services.release_seats(booking)
        CancellationRequest.objects.create(
            booking=booking, initiated_by=InitiatedBy.PASSENGER.value, reason=reason, status="COMPLETED",
            currency=booking.currency, base_fare=ZERO, airline_penalty=ZERO, platform_fee=ZERO, unused_taxes=ZERO,
            total_refund=ZERO, hours_before_departure=0, completed_at=timezone.now(), decided_by=user)
        notify(user, Notification.Kind.BOOKING_CANCELLED, f"Booking {booking.pnr} cancelled",
               "The booking was cancelled before payment, so nothing was charged.", booking)
        audit(user, "BOOKING_CANCELLED_UNPAID", booking, pnr=booking.pnr)
        return booking, None

    info = estimate_for_booking(booking)
    if to_money(expected_total_refund) != info["total_refund"]:
        raise Conflict(f"The refund estimate has changed to {info['total_refund']} {booking.currency}. "
                       "Please review it and confirm again.")
    est, ancillary, total = info["estimate"], info["ancillary_refund"], info["total_refund"]
    pending = booking.cancellation_requests.filter(status=CancellationRequest.Status.AWAITING_DECISION).first()
    fields = dict(
        initiated_by=info["initiated_by"].value, reason=reason, status=CancellationRequest.Status.COMPLETED,
        currency=booking.currency, base_fare=est.base_fare, airline_penalty=est.airline_penalty,
        platform_fee=est.platform_fee, unused_taxes=est.unused_taxes, ancillary_refund=ancillary, total_refund=total,
        uncovered_charges=est.uncovered_charges, hours_before_departure=est.hours_before_departure,
        is_simulated=est.is_simulated, decided_by=user, completed_at=timezone.now())
    if pending:
        for key, value in fields.items():
            setattr(pending, key, value)
        pending.save()
        request = pending
    else:
        request = CancellationRequest.objects.create(booking=booking, **fields)

    booking_services.record_status(booking, B.CANCELLED, reason=reason or "Cancelled by passenger", actor=user)
    if status is B.CONFIRMED:
        booking_services.release_seats(booking)
    refund = None
    if total > ZERO:
        refund = payment_services.issue_refund(booking=booking, amount=total)
        request.refund = refund
        request.save(update_fields=["refund", "updated_at"])
    notify(user, Notification.Kind.BOOKING_CANCELLED, f"Booking {booking.pnr} cancelled",
           f"Refund: {total} {booking.currency} (simulated)." if total > ZERO else "No refund is due under the fare rules.",
           booking)
    audit(user, "BOOKING_CANCELLED", booking, pnr=booking.pnr, total_refund=str(total), initiated_by=request.initiated_by)
    return booking, request


@transaction.atomic
def disrupt_flight_bookings(flight, *, actor=None):
    """An airline cancelled ``flight``: notify passengers, update booking statuses, prepare full-refund requests."""
    ids = list(Booking.objects.filter(segments__flight=flight, status__in=booking_services.ACTIVE)
               .values_list("id", flat=True).distinct())
    disrupted = unpaid_cancelled = 0
    for pk in ids:
        booking = Booking.objects.select_for_update().get(pk=pk)
        status = BookingStatus(booking.status)
        label = f"{flight.flight_number} on {flight.departure_at:%Y-%m-%d}"
        if status.value in booking_services.UNPAID:
            booking_services.record_status(booking, B.CANCELLED, reason=f"Flight {label} cancelled by airline", actor=actor)
            booking_services.release_seats(booking)
            notify(booking.user, Notification.Kind.FLIGHT_CANCELLED, f"Flight {flight.flight_number} cancelled",
                   f"The airline cancelled flight {label}. Your unpaid booking {booking.pnr} was cancelled; nothing was charged.", booking)
            unpaid_cancelled += 1
        elif status is B.CONFIRMED:
            estimate, ancillary, total = build_estimate(booking, InitiatedBy.AIRLINE)
            booking_services.record_status(booking, B.DISRUPTED, reason=f"Flight {label} cancelled by airline", actor=actor)
            CancellationRequest.objects.create(
                booking=booking, initiated_by=InitiatedBy.AIRLINE.value, reason=flight.cancellation_reason,
                status=CancellationRequest.Status.AWAITING_DECISION, currency=booking.currency,
                base_fare=estimate.base_fare, airline_penalty=estimate.airline_penalty, platform_fee=estimate.platform_fee,
                unused_taxes=estimate.unused_taxes, ancillary_refund=ancillary, total_refund=total,
                uncovered_charges=estimate.uncovered_charges, hours_before_departure=estimate.hours_before_departure,
                is_simulated=estimate.is_simulated)
            notify(booking.user, Notification.Kind.FLIGHT_CANCELLED, f"Flight {flight.flight_number} cancelled",
                   f"The airline cancelled flight {label}. You can request a full refund of {total} {booking.currency} "
                   "(simulated). Rebooking options are not available yet.", booking)
            disrupted += 1
    audit(actor, "FLIGHT_DISRUPTION_PROCESSED", flight, disrupted=disrupted, unpaid_cancelled=unpaid_cancelled)
    return {"bookings_disrupted": disrupted, "unpaid_bookings_cancelled": unpaid_cancelled}
