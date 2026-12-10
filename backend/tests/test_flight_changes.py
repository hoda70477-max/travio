import datetime as dt

import pytest
from django.utils import timezone

from apps.bookings.models import Booking, BookingSegment, FlightChange
from apps.catalog.models import Fare
from apps.payments.models import Payment, Refund

from .helpers import BOOKINGS, bearer, make_flight, make_user

pytestmark = pytest.mark.django_db


def create_change_quote(trip, fare, key="change-quote-1"):
    return trip.client.post(
        f"{BOOKINGS}{trip.booking_id}/change-quote/",
        {"fare_id": str(fare.pk)},
        format="json",
        HTTP_IDEMPOTENCY_KEY=key,
    )


def confirm_change(trip, change_id):
    return trip.client.post(
        f"{BOOKINGS}{trip.booking_id}/change-confirm/",
        {"change_id": str(change_id)},
        format="json",
    )


@pytest.fixture
def paid_trip(trip, confirmed):
    trip.booking_id = confirmed
    return trip


def replacement_fare(trip, *, base="150.00", taxes="20.00", seats=5, number="XA701"):
    flight = make_flight(
        trip.flight.airline,
        trip.flight.origin,
        trip.flight.destination,
        departure=trip.flight.departure_at + dt.timedelta(days=1),
        number=number,
        base=base,
        taxes=taxes,
        seats=seats,
        refundable=True,
    )
    return flight.fares.get()


def test_change_quote_is_created_for_same_route_and_cabin(paid_trip):
    fare = replacement_fare(paid_trip)
    response = create_change_quote(paid_trip, fare)

    assert response.status_code == 200, response.content
    change = FlightChange.objects.get(pk=response.json()["id"])
    assert change.status == FlightChange.Status.QUOTED
    assert change.old_fare_id != change.new_fare_id
    assert str(change.booking_id) == paid_trip.booking_id


def test_confirming_higher_fare_charges_difference_and_updates_inventory(paid_trip):
    fare = replacement_fare(paid_trip)
    quote = create_change_quote(paid_trip, fare)
    assert quote.status_code == 200, quote.content

    response = confirm_change(paid_trip, quote.json()["id"])
    assert response.status_code == 200, response.content

    change = FlightChange.objects.get(pk=quote.json()["id"])
    booking = Booking.objects.get(pk=paid_trip.booking_id)
    segment = BookingSegment.objects.get(booking=booking)

    assert change.status == FlightChange.Status.COMPLETED
    assert change.payment_id is not None
    assert change.refund_id is None
    assert segment.flight_id == fare.flight_id
    assert segment.fare_id == fare.pk
    assert booking.total_amount == change.new_total
    assert Fare.objects.get(pk=paid_trip.fare.pk).seats_available == 5
    assert Fare.objects.get(pk=fare.pk).seats_available == 4
    assert Payment.objects.filter(booking=booking).count() == 2


def test_reconfirming_completed_change_does_not_charge_twice(paid_trip):
    fare = replacement_fare(paid_trip)
    quote = create_change_quote(paid_trip, fare)
    assert quote.status_code == 200, quote.content

    first = confirm_change(paid_trip, quote.json()["id"])
    second = confirm_change(paid_trip, quote.json()["id"])

    assert first.status_code == second.status_code == 200
    assert Payment.objects.filter(booking_id=paid_trip.booking_id).count() == 2
    assert FlightChange.objects.filter(
        booking_id=paid_trip.booking_id,
        status=FlightChange.Status.COMPLETED,
    ).count() == 1


def test_confirming_lower_fare_refunds_difference(paid_trip):
    fare = replacement_fare(paid_trip, base="80.00", number="XA702")
    quote = create_change_quote(paid_trip, fare)
    assert quote.status_code == 200, quote.content

    response = confirm_change(paid_trip, quote.json()["id"])
    assert response.status_code == 200, response.content

    change = FlightChange.objects.get(pk=quote.json()["id"])
    assert change.status == FlightChange.Status.COMPLETED
    assert change.payment_id is None
    assert change.refund_id is not None
    assert Refund.objects.filter(payment__booking_id=paid_trip.booking_id).count() == 1


def test_lost_inventory_prevents_change_before_financial_action(paid_trip):
    fare = replacement_fare(paid_trip, number="XA703")
    quote = create_change_quote(paid_trip, fare)
    assert quote.status_code == 200, quote.content

    Fare.objects.filter(pk=fare.pk).update(seats_available=0)
    original_total = Booking.objects.get(pk=paid_trip.booking_id).total_amount
    original_payments = Payment.objects.filter(booking_id=paid_trip.booking_id).count()

    response = confirm_change(paid_trip, quote.json()["id"])

    assert response.status_code == 409, response.content
    assert Booking.objects.get(pk=paid_trip.booking_id).total_amount == original_total
    assert Payment.objects.filter(booking_id=paid_trip.booking_id).count() == original_payments
    assert FlightChange.objects.get(pk=quote.json()["id"]).status == FlightChange.Status.QUOTED


def test_another_user_cannot_quote_or_confirm_a_booking(api, paid_trip):
    fare = replacement_fare(paid_trip, number="XA704")
    quote = create_change_quote(paid_trip, fare)
    assert quote.status_code == 200, quote.content

    other = bearer(type(api)(), make_user("change-other@example.com"))
    quote_response = other.post(
        f"{BOOKINGS}{paid_trip.booking_id}/change-quote/",
        {"fare_id": str(fare.pk)},
        format="json",
        HTTP_IDEMPOTENCY_KEY="other-user-quote",
    )
    confirm_response = other.post(
        f"{BOOKINGS}{paid_trip.booking_id}/change-confirm/",
        {"change_id": quote.json()["id"]},
        format="json",
    )

    assert quote_response.status_code == 404
    assert confirm_response.status_code == 404


def test_different_route_is_rejected(paid_trip, airline_b, dxb):
    from .helpers import make_flight

    other_flight = make_flight(
        airline_b,
        dxb,
        paid_trip.flight.origin,
        departure=paid_trip.flight.departure_at + dt.timedelta(days=1),
        number="XB705",
    )
    response = create_change_quote(paid_trip, other_flight.fares.get())
    assert response.status_code == 400, response.content


