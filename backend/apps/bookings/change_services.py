from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.services import record as audit
from apps.catalog.models import Fare, FlightStatus
from apps.catalog.pricing_preview import quote_to_dict
from apps.common.money import ZERO
from apps.core.exceptions import Conflict
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.payments.domain import PAYMENT_STATE_MACHINE, PaymentStatus, RefundStatus
from apps.payments.models import Payment, PaymentTransaction
from apps.payments.services import issue_refund
from apps.payments.models import Refund
from apps.pricing.domain import PassengerSelection, build_quote
from apps.pricing.rules import payment_fee_rule, service_fee_rule

from .domain import BookingStatus
from .models import (
    Booking,
    BookingSegment,
    BookingStatusHistory,
    FlightChange,
    SeatAssignment,
)
from . import services as booking_services

B = BookingStatus
P = PaymentStatus
R = RefundStatus


def _quote_for_fare(booking, fare):
    passengers = list(booking.passengers.all())
    try:
        baggage = fare.baggage.to_domain()
    except Exception as exc:
        raise Conflict("The selected fare has no valid baggage policy.") from exc

    selections = [
        PassengerSelection(
            extra_kg=passenger.extra_kg,
            extra_pieces=passenger.extra_pieces,
        )
        for passenger in passengers
    ]
    return build_quote(
        currency=fare.currency,
        base_fare_per_passenger=fare.base_fare,
        taxes_per_passenger=fare.taxes,
        baggage_policy=baggage,
        selections=selections,
        service_fee_rule=service_fee_rule(),
        payment_fee_rule=payment_fee_rule(booking.payment_method),
    )


def _change_dict(change):
    return {
        "id": str(change.pk),
        "status": change.status,
        "old_flight_id": str(change.old_flight_id),
        "new_flight_id": str(change.new_flight_id),
        "old_flight_number": change.old_flight.flight_number,
        "new_flight_number": change.new_flight.flight_number,
        "old_departure": change.old_flight.departure_at,
        "new_departure": change.new_flight.departure_at,
        "old_total": str(change.old_total),
        "new_total": str(change.new_total),
        "difference_amount": str(change.difference_amount),
        "currency": change.currency,
        "price_snapshot": change.new_price_snapshot,
        "failure_reason": change.failure_reason,
        "completed_at": change.completed_at,
        "is_simulated": True,
    }


@transaction.atomic
def create_change_quote(*, user, booking_id, fare_id, idempotency_key):
    if not idempotency_key or len(idempotency_key) > 64:
        raise ValidationError({"Idempotency-Key": ["A valid idempotency key is required."]})

    booking = (
        Booking.objects.select_for_update()
        .filter(pk=booking_id, user=user)
        .first()
    )
    if booking is None:
        raise Conflict("Booking not found.")

    existing = FlightChange.objects.filter(
        booking=booking,
        idempotency_key=idempotency_key,
    ).first()
    if existing:
        return existing

    if booking.status not in (B.CONFIRMED.value, B.DISRUPTED.value):
        raise Conflict("Only confirmed or disrupted bookings can be changed.")

    segment = (
        BookingSegment.objects.select_related("flight", "fare")
        .filter(booking=booking)
        .order_by("sequence")
        .first()
    )
    if segment is None or booking.segments.count() != 1:
        raise Conflict("Flight changes currently support one direct flight only.")

    old_flight = segment.flight
    if old_flight.departure_at <= timezone.now():
        raise Conflict("A flight cannot be changed after departure.")

    new_fare = (
        Fare.objects.select_related("flight", "flight__origin", "flight__destination")
        .filter(pk=fare_id)
        .first()
    )
    if new_fare is None:
        raise Conflict("The selected fare was not found.")

    new_flight = new_fare.flight
    if new_flight.status != FlightStatus.SCHEDULED:
        raise Conflict("The selected flight is not available for booking.")
    if new_flight.departure_at <= timezone.now():
        raise Conflict("The selected flight has already departed.")
    if (
        new_flight.origin_id != old_flight.origin_id
        or new_flight.destination_id != old_flight.destination_id
    ):
        raise ValidationError({"fare_id": ["The new flight must use the same route."]})
    if new_fare.cabin_class != segment.fare.cabin_class:
        raise ValidationError({"fare_id": ["The new flight must use the same cabin class."]})
    if new_fare.currency != booking.currency:
        raise Conflict("The new fare currency must match the booking currency.")
    if new_fare.seats_available < booking.passengers.count():
        raise Conflict("There are not enough seats available on the selected flight.")
    if new_fare.pk == segment.fare_id:
        raise ValidationError({"fare_id": ["Choose a different flight fare."]})

    quote = _quote_for_fare(booking, new_fare)
    if quote.estimated_total > ZERO or quote.unavailable_lines:
        raise Conflict(
            "This fare contains estimated or unavailable charges and cannot be used for a confirmed flight change."
        )
    new_total = quote.total
    old_total = booking.total_amount
    snapshot = quote_to_dict(quote)

    change = FlightChange.objects.create(
        booking=booking,
        booking_segment=segment,
        requested_by=user,
        old_flight=old_flight,
        old_fare=segment.fare,
        new_flight=new_flight,
        new_fare=new_fare,
        old_total=old_total,
        new_total=new_total,
        difference_amount=new_total - old_total,
        currency=booking.currency,
        old_price_snapshot=booking.price_snapshot,
        new_price_snapshot=snapshot,
        old_ticket_numbers=[
            p.ticket_number for p in booking.passengers.all() if p.ticket_number
        ],
        idempotency_key=idempotency_key,
    )
    audit(user, "FLIGHT_CHANGE_QUOTED", change, booking_pnr=booking.pnr)
    return change


@transaction.atomic
def confirm_change(*, user, booking_id, change_id):
    booking = (
        Booking.objects.select_for_update()
        .filter(pk=booking_id, user=user)
        .first()
    )
    if booking is None:
        raise Conflict("Booking not found.")

    change = (
        FlightChange.objects.select_for_update()
        .select_related("old_fare", "new_fare", "new_flight", "booking_segment")
        .filter(pk=change_id, booking=booking)
        .first()
    )
    if change is None:
        raise Conflict("Flight change quote not found.")
    if change.status == FlightChange.Status.COMPLETED:
        return change
    if change.status != FlightChange.Status.QUOTED:
        raise Conflict("This flight change quote can no longer be used.")
    if booking.status not in (B.CONFIRMED.value, B.DISRUPTED.value):
        raise Conflict("The booking is no longer eligible for a flight change.")
    if change.new_flight.status != FlightStatus.SCHEDULED:
        raise Conflict("The selected flight is no longer available.")
    if change.new_flight.departure_at <= timezone.now():
        raise Conflict("The selected flight has already departed.")

    change.status = FlightChange.Status.PROCESSING
    change.save(update_fields=["status", "updated_at"])

    passenger_count = booking.passengers.count()
    old_fare = Fare.objects.select_for_update().get(pk=change.old_fare_id)
    new_fare = Fare.objects.select_for_update().get(pk=change.new_fare_id)

    if new_fare.seats_available < passenger_count:
        raise Conflict("The selected flight no longer has enough available seats.")

    difference = change.difference_amount

    if difference > ZERO:
        from integrations.payments import get_gateway

        payment = Payment.objects.create(
            booking=booking,
            method=booking.payment_method,
            amount=difference,
            currency=booking.currency,
            idempotency_key=f"change-{change.pk}",
        )
        result = get_gateway().charge(
            amount=difference,
            currency=booking.currency,
            reference=f"change-{booking.pnr}",
            simulate="SUCCESS",
        )
        payment.provider_reference = result.reference
        PaymentTransaction.objects.create(
            payment=payment,
            kind=PaymentTransaction.Kind.CHARGE,
            amount=difference,
            succeeded=result.success,
            provider_reference=result.reference,
            note=result.failure_reason,
        )
        if result.success:
            PAYMENT_STATE_MACHINE.ensure(P(payment.status), P.SUCCEEDED)
            payment.status = P.SUCCEEDED.value
            payment.save(update_fields=["status", "provider_reference", "updated_at"])
            change.payment = payment
        else:
            PAYMENT_STATE_MACHINE.ensure(P(payment.status), P.FAILED)
            payment.status = P.FAILED.value
            payment.failure_reason = result.failure_reason
            payment.save(update_fields=["status", "provider_reference", "failure_reason", "updated_at"])
            change.payment = payment
            change.status = FlightChange.Status.FAILED
            change.failure_reason = result.failure_reason or "Additional payment failed."
            change.save(update_fields=["status", "payment", "failure_reason", "updated_at"])
            return change

    elif difference < ZERO:
        amount = abs(difference)
        eligible = Payment.objects.filter(
            booking=booking,
            status__in=[P.SUCCEEDED.value, P.PARTIALLY_REFUNDED.value],
        ).order_by("-created_at")

        source_payment = None
        for candidate in eligible:
            already_refunded = sum(
                (
                    item.amount
                    for item in candidate.refunds.exclude(status=R.FAILED.value)
                ),
                ZERO,
            )
            if candidate.amount - already_refunded >= amount:
                source_payment = candidate
                break

        if source_payment is None:
            raise Conflict("There is no single original payment with enough refundable balance.")

        refund = issue_refund(
            booking=booking,
            amount=amount,
            payment_id=source_payment.pk,
            simulate="SUCCESS",
        )
        change.refund = refund
        if refund.status != R.COMPLETED.value:
            change.status = FlightChange.Status.FAILED
            change.failure_reason = refund.failure_reason or "The refund could not be completed."
            change.save(update_fields=["status", "refund", "failure_reason", "updated_at"])
            return change

    if old_fare.pk != new_fare.pk:
        new_fare.seats_available -= passenger_count
        old_fare.seats_available = min(
            old_fare.seats_total,
            old_fare.seats_available + passenger_count,
        )
        new_fare.save(update_fields=["seats_available", "updated_at"])
        old_fare.save(update_fields=["seats_available", "updated_at"])

    SeatAssignment.objects.filter(
        booking_segment=change.booking_segment,
        status__in=[
            SeatAssignment.Status.HELD,
            SeatAssignment.Status.CONFIRMED,
        ],
    ).update(status=SeatAssignment.Status.RELEASED)

    change.booking_segment.flight = change.new_flight
    change.booking_segment.fare = new_fare
    change.booking_segment.save(update_fields=["flight", "fare", "updated_at"])

    booking.total_amount = change.new_total
    booking.price_snapshot = change.new_price_snapshot
    booking.base_fare_total = new_fare.base_fare * passenger_count
    booking.taxes_total = new_fare.taxes * passenger_count
    booking.save(
        update_fields=[
            "total_amount",
            "price_snapshot",
            "base_fare_total",
            "taxes_total",
            "updated_at",
        ]
    )

    booking_services._issue_tickets(booking)

    if booking.status == B.DISRUPTED.value:
        booking_services.record_status(
            booking,
            B.CONFIRMED,
            reason="Passenger flight change completed (simulated).",
            actor=user,
        )

    change.status = FlightChange.Status.COMPLETED
    change.completed_at = timezone.now()
    change.save(
        update_fields=[
            "status",
            "completed_at",
            "payment",
            "refund",
            "updated_at",
        ]
    )

    notify(
        booking.user,
        Notification.Kind.BOOKING_CONFIRMED,
        f"Flight changed for {booking.pnr}",
        "Your flight change is complete. New ticket details are available.",
        booking,
    )
    audit(user, "FLIGHT_CHANGE_COMPLETED", change, booking_pnr=booking.pnr)
    return change
