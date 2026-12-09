"""Booking use cases. All prices come from the backend pricing engine; the client never supplies amounts."""
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import IntegrityError, transaction
from django.db.models import F
from django.db.models.functions import Least
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.audit.services import record as audit
from apps.catalog.models import Fare, Flight, FlightStatus
from apps.catalog.pricing_preview import quote_to_dict
from apps.common.money import ZERO
from apps.common.state_machine import InvalidTransition
from apps.core.exceptions import Conflict
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.passengers.models import Passenger
from apps.pricing.domain import LineType, PassengerSelection, build_quote
from apps.pricing.rules import payment_fee_rule, service_fee_rule

from .domain import (BOOKING_STATE_MACHINE, BookingStatus, generate_ticket_number, generate_unique_pnr,
                     passenger_age)
from .models import Booking, BookingPassenger, BookingSegment, BookingStatusHistory

B = BookingStatus
UNPAID = (B.PENDING_PAYMENT.value, B.PAYMENT_FAILED.value)
ACTIVE = (B.PENDING_PAYMENT.value, B.PAYMENT_FAILED.value, B.CONFIRMED.value, B.DISRUPTED.value)


def record_status(booking, target, *, reason="", actor=None):
    """Move a booking along an allowed transition and write the history row."""
    current = BookingStatus(booking.status)
    try:
        BOOKING_STATE_MACHINE.ensure(current, target)
    except InvalidTransition as exc:
        raise Conflict(str(exc)) from exc
    booking.status = target.value
    booking.save(update_fields=["status", "updated_at"])
    BookingStatusHistory.objects.create(booking=booking, from_status=current.value, to_status=target.value,
                                        reason=reason, actor=actor if getattr(actor, "pk", None) else None)


def release_seats(booking):
    """Return a booking's seats to inventory (never above the cabin's total)."""
    count = booking.passengers.count()
    for segment in booking.segments.all():
        Fare.objects.filter(pk=segment.fare_id).update(
            seats_available=Least(F("seats_available") + count, F("seats_total")))


def _issue_tickets(booking):
    for entry in booking.passengers.all():
        for _ in range(10):
            ticket = generate_ticket_number()
            if not BookingPassenger.objects.filter(ticket_number=ticket).exists():
                entry.ticket_number = ticket
                entry.save(update_fields=["ticket_number", "updated_at"])
                break
        else:
            raise RuntimeError("Could not generate a unique ticket number")


def confirm_booking(booking, *, actor=None):
    """Called after a successful (simulated) payment."""
    record_status(booking, B.CONFIRMED, reason="Payment received (simulated)", actor=actor)
    booking.expires_at = None
    booking.save(update_fields=["expires_at", "updated_at"])
    _issue_tickets(booking)
    notify(booking.user, Notification.Kind.BOOKING_CONFIRMED, f"Booking {booking.pnr} confirmed",
           "Your simulated payment succeeded and your e-ticket is ready.", booking)
    audit(actor or booking.user, "BOOKING_CONFIRMED", booking, pnr=booking.pnr)


# --------------------------------------------------------------------------- create
def create_booking(*, user, fare_id, items, payment_method, contact_email, idempotency_key=None):
    """Returns ``(booking, created)``. A repeated ``idempotency_key`` returns the original booking."""
    if idempotency_key:
        existing = Booking.objects.filter(user=user, idempotency_key=idempotency_key).first()
        if existing:
            return existing, False
    release_expired_holds()
    try:
        return _create_booking(user=user, fare_id=fare_id, items=items, payment_method=payment_method,
                               contact_email=contact_email, idempotency_key=idempotency_key), True
    except IntegrityError:
        existing = Booking.objects.filter(user=user, idempotency_key=idempotency_key).first() if idempotency_key else None
        if existing:                      # two identical requests raced; the other one won
            return existing, False
        raise


@transaction.atomic
def _create_booking(*, user, fare_id, items, payment_method, contact_email, idempotency_key):
    cfg = settings.TRAVIO_BOOKING
    try:
        fare = Fare.objects.select_for_update().get(pk=fare_id)         # row lock: serialises competing bookings
    except Fare.DoesNotExist as exc:
        raise NotFound("Fare not found.") from exc
    flight = Flight.objects.select_related("airline", "origin", "destination").get(pk=fare.flight_id)
    now = timezone.now()
    if flight.status != FlightStatus.SCHEDULED or not flight.airline.is_active:
        raise Conflict("This flight is no longer available.")
    if flight.departure_at - now < timedelta(hours=cfg["CLOSES_HOURS_BEFORE_DEPARTURE"]):
        raise ValidationError({"fare_id": ["Booking for this flight has closed."]})

    ids = [item["passenger_id"] for item in items]
    if len(set(ids)) != len(ids):
        raise ValidationError({"passengers": ["Each passenger can only be added once."]})
    passengers = {p.pk: p for p in Passenger.objects.filter(owner=user, pk__in=ids)}
    if len(passengers) != len(ids):
        raise ValidationError({"passengers": ["One or more passengers were not found in your account."]})
    for person in passengers.values():
        if passenger_age(person.date_of_birth, flight.departure_at.date()) < cfg["MIN_AGE"]:
            raise ValidationError({"passengers": [
                f"{person} must be at least {cfg['MIN_AGE']} on the travel date. Child and infant fares are not supported yet."]})

    count = len(items)
    if fare.seats_available < count:
        raise Conflict(f"Only {fare.seats_available} seat(s) left in this cabin.")
    if BookingPassenger.objects.filter(passenger_id__in=ids, booking__segments__flight=flight,
                                       booking__status__in=ACTIVE).exists():
        raise Conflict("One of these passengers already has an active booking on this flight.")

    try:
        baggage_policy = fare.baggage.to_domain()
    except ObjectDoesNotExist as exc:
        raise Conflict("This fare has no baggage policy and cannot be booked.") from exc
    quote = build_quote(
        currency=fare.currency, base_fare_per_passenger=fare.base_fare, taxes_per_passenger=fare.taxes,
        baggage_policy=baggage_policy,
        selections=[PassengerSelection(extra_kg=i["extra_kg"], extra_pieces=i["extra_pieces"]) for i in items],
        service_fee_rule=service_fee_rule(), payment_fee_rule=payment_fee_rule(payment_method),
    )
    if not quote.is_complete:
        raise ValidationError({"passengers": [
            "The airline has not published a price for the extra baggage you selected, so it cannot be booked online."]})
    base = sum((l.amount for l in quote.lines if l.line_type is LineType.BASE_FARE), ZERO)
    taxes = sum((l.amount for l in quote.lines if l.line_type is LineType.TAXES), ZERO)

    Fare.objects.filter(pk=fare.pk).update(seats_available=F("seats_available") - count)
    booking = Booking.objects.create(
        pnr=generate_unique_pnr(lambda candidate: Booking.objects.filter(pnr=candidate).exists()),
        user=user, status=B.PENDING_PAYMENT.value, currency=quote.currency, total_amount=quote.total,
        base_fare_total=base, taxes_total=taxes, price_snapshot=quote_to_dict(quote), payment_method=payment_method,
        contact_email=contact_email, expires_at=now + timedelta(minutes=cfg["HOLD_MINUTES"]),
        idempotency_key=idempotency_key,
    )
    BookingSegment.objects.create(booking=booking, sequence=0, flight=flight, fare=fare)
    for item in items:
        person = passengers[item["passenger_id"]]
        BookingPassenger.objects.create(
            booking=booking, passenger=person, first_name=person.first_name, last_name=person.last_name,
            date_of_birth=person.date_of_birth, nationality=person.nationality,
            extra_kg=item["extra_kg"], extra_pieces=item["extra_pieces"])
    BookingStatusHistory.objects.create(booking=booking, from_status="", to_status=B.PENDING_PAYMENT.value,
                                        reason="Booking created", actor=user)
    audit(user, "BOOKING_CREATED", booking, pnr=booking.pnr, total=str(booking.total_amount))
    return booking


# --------------------------------------------------------------------------- expiry / unpaid cancellation
def release_expired_holds(now=None):
    """Expire unpaid bookings whose payment window has passed and return their seats. Returns how many."""
    now = now or timezone.now()
    ids = list(Booking.objects.filter(status__in=UNPAID, expires_at__lt=now).values_list("id", flat=True))
    released = 0
    for pk in ids:
        with transaction.atomic():
            booking = Booking.objects.select_for_update().get(pk=pk)
            if booking.status not in UNPAID or booking.expires_at is None or booking.expires_at >= now:
                continue
            record_status(booking, B.EXPIRED, reason="Payment window expired")
            release_seats(booking)
            notify(booking.user, Notification.Kind.BOOKING_EXPIRED, f"Booking {booking.pnr} expired",
                   "The payment window passed, so the seats were released. You can search and book again.", booking)
            released += 1
    return released
