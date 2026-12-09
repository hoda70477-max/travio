import datetime as dt
import re

import pytest
from django.utils import timezone

from apps.bookings import services
from apps.bookings.models import Booking, BookingStatusHistory
from apps.catalog.models import Fare
from apps.notifications.models import Notification

from .helpers import BOOKINGS, bearer, book, booking_payload, make_flight, make_passenger, make_user

pytestmark = pytest.mark.django_db


def seats(fare):
    return Fare.objects.get(pk=fare.pk).seats_available


def test_create_booking_prices_everything_on_the_server(trip):
    response = book(trip.client, trip.fare, trip.person)
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["status"] == "PENDING_PAYMENT"
    assert re.fullmatch(r"[A-HJ-NP-Z2-9]{6}", body["pnr"])
    assert body["total_amount"] == "128.13"           # 100 + 20 taxes + 5 service = 125; card fee 2.5% = 3.13
    assert body["price"]["total"] == "128.13" and body["price"]["is_simulated"] is True
    assert body["can_pay"] is True and body["can_cancel"] is True and body["is_simulated"] is True
    assert body["expires_at"] is not None and body["passengers"][0]["ticket_number"] is None
    assert body["flight"]["flight_number"] == "XA500"
    assert seats(trip.fare) == 4


def test_client_cannot_set_prices(trip):
    payload = booking_payload(trip.fare, trip.person)
    payload.update(total_amount="1.00", base_fare_total="1.00", price={"total": "1.00"}, status="CONFIRMED", pnr="AAAAAA")
    body = trip.client.post(BOOKINGS, payload, format="json").json()
    assert body["total_amount"] == "128.13" and body["status"] == "PENDING_PAYMENT" and body["pnr"] != "AAAAAA"


def test_extra_baggage_is_priced_by_the_server(trip):
    body = book(trip.client, trip.fare, trip.person, extra_kg=10).json()
    assert body["total_amount"] == "210.13" and body["passengers"][0]["extra_kg"] == 10


def test_extra_baggage_without_a_published_price_cannot_be_booked(trip):
    trip.fare.baggage.extra_kg_price = None
    trip.fare.baggage.save()
    assert book(trip.client, trip.fare, trip.person, extra_kg=5).status_code == 400
    assert book(trip.client, trip.fare, trip.person).status_code == 201      # no extras: fine


def test_passengers_must_belong_to_the_account(trip):
    stranger = make_passenger(make_user("other@example.com"))
    response = book(trip.client, trip.fare, stranger)
    assert response.status_code == 400 and "passengers" in response.json()["errors"]
    assert seats(trip.fare) == 5


def test_minimum_age_is_checked_on_the_travel_date(trip):
    child = make_passenger(trip.user, first_name="Kid", date_of_birth=dt.date(2025, 1, 1))
    assert book(trip.client, trip.fare, child).status_code == 400


def test_not_enough_seats_is_a_conflict(trip):
    second = make_passenger(trip.user, first_name="Sam")
    Fare.objects.filter(pk=trip.fare.pk).update(seats_available=1)
    assert book(trip.client, trip.fare, trip.person, second).status_code == 409
    assert seats(trip.fare) == 1


def test_the_same_passenger_cannot_hold_two_active_bookings_on_one_flight(trip):
    assert book(trip.client, trip.fare, trip.person).status_code == 201
    assert book(trip.client, trip.fare, trip.person).status_code == 409
    assert Booking.objects.count() == 1 and seats(trip.fare) == 4


def test_idempotency_key_makes_retries_safe(trip):
    first = book(trip.client, trip.fare, trip.person, key="checkout-1")
    again = book(trip.client, trip.fare, trip.person, key="checkout-1")
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["id"] == again.json()["id"]
    assert Booking.objects.count() == 1 and seats(trip.fare) == 4


def test_booking_closes_shortly_before_departure(api, passenger, airline_a, cai, dxb):
    soon = make_flight(airline_a, cai, dxb, departure=timezone.now() + dt.timedelta(hours=1), number="XA901")
    client = bearer(api, passenger)
    assert book(client, soon.fares.get(), make_passenger(passenger)).status_code == 400


def test_cancelled_flights_cannot_be_booked(trip):
    trip.flight.status = "CANCELLED"
    trip.flight.save()
    assert book(trip.client, trip.fare, trip.person).status_code == 409


def test_price_snapshot_is_immutable(trip):
    booking_id = book(trip.client, trip.fare, trip.person).json()["id"]
    Fare.objects.filter(pk=trip.fare.pk).update(base_fare="999.00")
    body = trip.client.get(f"{BOOKINGS}{booking_id}/").json()
    assert body["total_amount"] == "128.13" and body["price"]["total"] == "128.13"


def test_bookings_are_private_to_their_owner(api, trip):
    booking_id = book(trip.client, trip.fare, trip.person).json()["id"]
    other = bearer(type(api)(), make_user("other@example.com"))
    assert other.get(f"{BOOKINGS}{booking_id}/").status_code == 404
    assert other.get(BOOKINGS).json()["count"] == 0
    assert trip.client.get(BOOKINGS).json()["count"] == 1


def test_only_passengers_can_use_booking_endpoints(api, admin_user, staff_a):
    assert api.get(BOOKINGS).status_code == 401
    assert bearer(api, admin_user).get(BOOKINGS).status_code == 403
    assert bearer(api, staff_a).get(BOOKINGS).status_code == 403


def test_list_can_be_filtered_by_status(trip):
    book(trip.client, trip.fare, trip.person)
    assert trip.client.get(BOOKINGS, {"status": "PENDING_PAYMENT"}).json()["count"] == 1
    assert trip.client.get(BOOKINGS, {"status": "CONFIRMED"}).json()["count"] == 0


def test_status_history_is_recorded(trip):
    booking_id = book(trip.client, trip.fare, trip.person).json()["id"]
    history = BookingStatusHistory.objects.filter(booking_id=booking_id)
    assert [(h.from_status, h.to_status) for h in history] == [("", "PENDING_PAYMENT")]


@pytest.mark.parametrize("mutate", [
    lambda p: p.update(passengers=[]),
    lambda p: p.update(passengers=p["passengers"] * 2),                  # same passenger twice
    lambda p: p.pop("payment_method"),
    lambda p: p.update(payment_method="CASH"),
    lambda p: p.update(fare_id="not-a-uuid"),
])
def test_invalid_booking_requests(trip, mutate):
    payload = booking_payload(trip.fare, trip.person)
    mutate(payload)
    assert trip.client.post(BOOKINGS, payload, format="json").status_code == 400
    assert seats(trip.fare) == 5


def test_unknown_fare_is_404(trip):
    payload = {**booking_payload(trip.fare, trip.person), "fare_id": "00000000-0000-0000-0000-000000000000"}
    assert trip.client.post(BOOKINGS, payload, format="json").status_code == 404


# ----------------------------------------------------------------------------- expiry of unpaid holds
def test_expired_unpaid_bookings_release_their_seats(trip):
    booking_id = book(trip.client, trip.fare, trip.person).json()["id"]
    Booking.objects.filter(pk=booking_id).update(expires_at=timezone.now() - dt.timedelta(minutes=1))
    assert services.release_expired_holds() == 1
    assert Booking.objects.get(pk=booking_id).status == "EXPIRED"
    assert seats(trip.fare) == 5
    assert Notification.objects.filter(user=trip.user, kind="BOOKING_EXPIRED").count() == 1
    assert services.release_expired_holds() == 0                      # idempotent


def test_unexpired_bookings_are_left_alone(trip):
    book(trip.client, trip.fare, trip.person)
    assert services.release_expired_holds() == 0 and seats(trip.fare) == 4


def test_a_new_booking_reuses_seats_freed_by_an_expired_hold(trip):
    Fare.objects.filter(pk=trip.fare.pk).update(seats_available=1)
    first = book(trip.client, trip.fare, trip.person).json()["id"]
    assert seats(trip.fare) == 0
    Booking.objects.filter(pk=first).update(expires_at=timezone.now() - dt.timedelta(minutes=1))
    other_user = make_user("other@example.com")
    client = bearer(type(trip.client)(), other_user)
    assert book(client, trip.fare, make_passenger(other_user)).status_code == 201
