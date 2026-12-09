import datetime as dt

import pytest
from django.utils import timezone

from apps.bookings.models import Booking
from apps.catalog.models import Fare
from apps.notifications.models import Notification
from apps.payments.models import Payment, PaymentTransaction, Refund
from apps.servicing.models import CancellationRequest

from .helpers import BOOKINGS, bearer, book, make_flight, make_passenger, make_user, pay

pytestmark = pytest.mark.django_db


def estimate(client, booking_id):
    return client.get(f"{BOOKINGS}{booking_id}/cancellation-estimate/")


def cancel(client, booking_id, expected, reason="Change of plans"):
    return client.post(f"{BOOKINGS}{booking_id}/cancel/", {"reason": reason, "expected_total_refund": expected}, format="json")


def seats(trip):
    return Fare.objects.get(pk=trip.fare.pk).seats_available


def test_refund_estimate_follows_the_documented_formula(trip, confirmed):
    body = estimate(trip.client, confirmed).json()
    # more than 72h before departure: 10% penalty on a 100.00 base fare; platform fee 15.00; taxes 20.00 are returned
    assert (body["base_fare"], body["airline_penalty"], body["platform_fee"], body["unused_taxes"]) == \
        ("100.00", "10.00", "15.00", "20.00")
    assert body["total_refund"] == "95.00"                                  # 100 - (10 + 15) + 20
    assert body["formula"].startswith("Net refund = base fare")
    assert body["is_simulated"] is True and "simulated" in body["disclaimer"].lower()
    assert "not refunded" in body["note"]
    assert len(body["explanation"]) >= 5


def test_non_refundable_fares_forfeit_the_base_fare(trip, confirmed):
    Fare.objects.filter(pk=trip.fare.pk).update(is_refundable=False)
    assert estimate(trip.client, confirmed).json()["total_refund"] == "5.00"       # 100 - (100 + 15) + 20


def test_late_cancellations_hit_the_highest_penalty_tier(trip, confirmed):
    soon = timezone.now() + dt.timedelta(hours=10)
    trip.flight.departure_at, trip.flight.arrival_at = soon, soon + dt.timedelta(hours=3)
    trip.flight.save()
    body = estimate(trip.client, confirmed).json()
    assert body["airline_penalty"] == "100.00" and body["total_refund"] == "5.00"


def test_cancelling_refunds_the_passenger_and_restores_the_seat(trip, confirmed):
    response = cancel(trip.client, confirmed, "95.00")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == "CANCELLED" and body["can_cancel"] is False
    request = body["cancellation_requests"][0]
    assert request["initiated_by"] == "PASSENGER" and request["total_refund"] == "95.00"
    assert request["refund"]["status"] == "COMPLETED" and request["refund"]["amount"] == "95.00"
    assert seats(trip) == 5
    payment = Payment.objects.get(booking_id=confirmed)
    assert payment.status == "PARTIALLY_REFUNDED"                         # 95.00 of 128.13 returned
    kinds = sorted(PaymentTransaction.objects.values_list("kind", flat=True))
    assert kinds == ["CHARGE", "REFUND"]
    assert {n.kind for n in Notification.objects.filter(user=trip.user)} >= {"BOOKING_CANCELLED", "REFUND_UPDATE"}
    assert trip.client.get("/api/v1/me/refunds/").json()["results"][0]["amount"] == "95.00"
    assert [h["to_status"] for h in body["history"]] == ["PENDING_PAYMENT", "CONFIRMED", "CANCELLED"]


def test_the_passenger_must_confirm_the_amount_they_were_shown(trip, confirmed):
    response = cancel(trip.client, confirmed, "500.00")
    assert response.status_code == 409 and "95.00" in response.json()["detail"]
    assert Booking.objects.get(pk=confirmed).status == "CONFIRMED"
    assert not Refund.objects.exists() and seats(trip) == 4
    assert trip.client.post(f"{BOOKINGS}{confirmed}/cancel/", {}, format="json").status_code == 400


def test_a_booking_cannot_be_cancelled_twice(trip, confirmed):
    assert cancel(trip.client, confirmed, "95.00").status_code == 200
    assert cancel(trip.client, confirmed, "95.00").status_code == 409
    assert Refund.objects.count() == 1 and seats(trip) == 5


def test_cancelling_an_unpaid_booking_charges_and_refunds_nothing(trip):
    booking_id = book(trip.client, trip.fare, trip.person).json()["id"]
    assert estimate(trip.client, booking_id).json()["total_refund"] == "0.00"
    response = cancel(trip.client, booking_id, "0.00")
    assert response.status_code == 200 and response.json()["status"] == "CANCELLED"
    assert seats(trip) == 5 and not Payment.objects.exists() and not Refund.objects.exists()


def test_a_cancellation_with_nothing_to_refund_is_still_recorded(api, trip, airline_a, cai, dxb):
    flight = make_flight(airline_a, cai, dxb, taxes="0.00", number="XA610")      # no taxes to give back
    fare = flight.fares.get()
    soon = timezone.now() + dt.timedelta(hours=10)
    flight.departure_at, flight.arrival_at = soon, soon + dt.timedelta(hours=3)
    flight.save()
    booking_id = book(trip.client, fare, trip.person).json()["id"]
    pay(trip.client, booking_id)
    body = estimate(trip.client, booking_id).json()
    assert body["total_refund"] == "0.00" and body["uncovered_charges"] == "15.00"      # 100 - (100 + 15) = -15, floored
    assert cancel(trip.client, booking_id, "0.00").status_code == 200
    assert not Refund.objects.exists()
    assert CancellationRequest.objects.get(booking_id=booking_id).uncovered_charges == 15


def test_departed_flights_cannot_be_cancelled(trip, confirmed):
    past = timezone.now() - dt.timedelta(hours=5)
    trip.flight.departure_at, trip.flight.arrival_at = past, past + dt.timedelta(hours=3)
    trip.flight.save()
    assert estimate(trip.client, confirmed).status_code == 409
    assert cancel(trip.client, confirmed, "0.00").status_code == 409
    assert Booking.objects.get(pk=confirmed).status == "CONFIRMED"


def test_other_users_cannot_see_or_cancel_a_booking(trip, confirmed):
    other = bearer(type(trip.client)(), make_user("other@example.com"))
    assert estimate(other, confirmed).status_code == 404
    assert cancel(other, confirmed, "95.00").status_code == 404
    assert Booking.objects.get(pk=confirmed).status == "CONFIRMED"


def test_cancellation_history_is_kept(trip, confirmed):
    cancel(trip.client, confirmed, "95.00", reason="Illness")
    row = CancellationRequest.objects.get(booking_id=confirmed)
    assert row.reason == "Illness" and row.status == "COMPLETED" and row.completed_at is not None
    assert row.refund_id == Refund.objects.get().id
