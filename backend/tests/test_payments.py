import datetime as dt

import pytest
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.bookings.models import Booking
from apps.catalog.models import Fare
from apps.notifications.models import Notification
from apps.payments.models import Payment

from .helpers import BOOKINGS, bearer, book, make_user, pay

pytestmark = pytest.mark.django_db


@pytest.fixture
def pending(trip):
    return book(trip.client, trip.fare, trip.person).json()["id"]


def booking(client, booking_id):
    return client.get(f"{BOOKINGS}{booking_id}/").json()


def test_successful_payment_confirms_the_booking_and_issues_tickets(trip, pending):
    response = pay(trip.client, pending)
    assert response.status_code == 201, response.content
    assert response.json()["status"] == "SUCCEEDED" and response.json()["is_simulated"] is True
    body = booking(trip.client, pending)
    assert body["status"] == "CONFIRMED" and body["expires_at"] is None and body["can_pay"] is False
    assert body["passengers"][0]["ticket_number"].startswith("TRV-")
    assert Notification.objects.filter(user=trip.user, kind="BOOKING_CONFIRMED").count() == 1
    assert AuditLog.objects.filter(action="PAYMENT_SUCCEEDED").count() == 1


def test_e_ticket_is_only_available_after_confirmation(trip, pending):
    assert trip.client.get(f"{BOOKINGS}{pending}/ticket/").status_code == 400
    pay(trip.client, pending)
    ticket = trip.client.get(f"{BOOKINGS}{pending}/ticket/").json()
    assert ticket["is_simulated"] is True and "not valid for real travel" in ticket["notice"]
    assert ticket["passengers"][0]["ticket_number"].startswith("TRV-") and ticket["total_paid"] == "128.13"


def test_declined_payment_keeps_the_seats_and_allows_a_retry(trip, pending):
    declined = pay(trip.client, pending, key="try-1", simulate="DECLINED")
    assert declined.status_code == 201 and declined.json()["status"] == "FAILED"
    assert "declined" in declined.json()["failure_reason"].lower()
    body = booking(trip.client, pending)
    assert body["status"] == "PAYMENT_FAILED" and body["can_pay"] is True
    assert Fare.objects.get(pk=trip.fare.pk).seats_available == 4            # still held
    assert Notification.objects.filter(kind="PAYMENT_FAILED").count() == 1
    retry = pay(trip.client, pending, key="try-2")
    assert retry.json()["status"] == "SUCCEEDED"
    assert booking(trip.client, pending)["status"] == "CONFIRMED"
    assert Payment.objects.filter(booking_id=pending).count() == 2


def test_gateway_errors_are_handled_like_declines(trip, pending):
    assert pay(trip.client, pending, simulate="ERROR").json()["status"] == "FAILED"
    assert booking(trip.client, pending)["status"] == "PAYMENT_FAILED"


def test_replaying_a_payment_request_never_charges_twice(trip, pending):
    first = pay(trip.client, pending, key="same")
    again = pay(trip.client, pending, key="same")
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["id"] == again.json()["id"]
    assert Payment.objects.filter(booking_id=pending).count() == 1


def test_a_cancelled_booking_cannot_be_paid(trip):
    booking_id = book(trip.client, trip.fare, trip.person).json()["id"]

    cancelled = trip.client.post(
        f"{BOOKINGS}{booking_id}/cancel/",
        {"expected_total_refund": "0.00"},
        format="json",
    )
    assert cancelled.status_code == 200, cancelled.content
    assert cancelled.json()["status"] == "CANCELLED"

    response = pay(trip.client, booking_id, key="after-cancellation")

    assert response.status_code == 409
    assert Payment.objects.filter(booking_id=booking_id).count() == 0
    assert booking(trip.client, booking_id)["status"] == "CANCELLED"

def test_an_idempotency_key_is_required_for_payment(trip, pending):
    response = trip.client.post(f"{BOOKINGS}{pending}/pay/", {"method": "CARD"}, format="json")
    assert response.status_code == 400 and not Payment.objects.exists()


def test_invalid_payment_requests(trip, pending):
    assert pay(trip.client, pending, method="PAYPAL").status_code == 400
    assert pay(trip.client, pending, simulate="MAYBE").status_code == 400
    assert not Payment.objects.exists()


def test_a_confirmed_booking_cannot_be_paid_again(trip, pending):
    pay(trip.client, pending, key="a")
    assert pay(trip.client, pending, key="b").status_code == 409
    assert Payment.objects.filter(booking_id=pending).count() == 1


def test_other_users_bookings_cannot_be_paid(api, trip, pending):
    other = bearer(type(api)(), make_user("other@example.com"))
    assert pay(other, pending).status_code == 404
    assert not Payment.objects.exists()


def test_paying_after_the_window_expires_releases_the_seats(trip, pending):
    Booking.objects.filter(pk=pending).update(expires_at=timezone.now() - dt.timedelta(minutes=1))
    response = pay(trip.client, pending)
    assert response.status_code == 409
    assert Booking.objects.get(pk=pending).status == "EXPIRED"
    assert Fare.objects.get(pk=trip.fare.pk).seats_available == 5 and not Payment.objects.exists()


def test_simulation_switch_is_ignored_when_controls_are_off(trip, pending, settings):
    settings.TRAVIO_SIMULATION_CONTROLS = False
    assert pay(trip.client, pending, simulate="DECLINED").json()["status"] == "SUCCEEDED"


def test_receipt(trip, pending):
    failed = pay(trip.client, pending, key="x", simulate="DECLINED").json()["id"]
    assert trip.client.get(f"/api/v1/payments/{failed}/receipt/").status_code == 400
    paid = pay(trip.client, pending, key="y").json()["id"]
    receipt = trip.client.get(f"/api/v1/payments/{paid}/receipt/").json()
    assert receipt["amount"] == "128.13" and receipt["is_simulated"] is True
    assert {l["line_type"] for l in receipt["lines"]} >= {"BASE_FARE", "TAXES", "SERVICE_FEE", "PAYMENT_FEE"}
    assert receipt["receipt_number"].startswith("RCPT-")
    other = bearer(type(trip.client)(), make_user("other@example.com"))
    assert other.get(f"/api/v1/payments/{paid}/receipt/").status_code == 404


def test_transaction_history_lists_failed_and_successful_attempts(trip, pending):
    pay(trip.client, pending, key="x", simulate="DECLINED")
    pay(trip.client, pending, key="y")
    rows = trip.client.get("/api/v1/me/transactions/").json()["results"]
    assert sorted(r["succeeded"] for r in rows) == [False, True]
    assert {r["booking_pnr"] for r in rows} == {Booking.objects.get(pk=pending).pnr}
    other = bearer(type(trip.client)(), make_user("other@example.com"))
    assert other.get("/api/v1/me/transactions/").json()["count"] == 0


def test_no_card_data_can_be_stored_or_accepted(trip, pending):
    names = {f.name for f in Payment._meta.get_fields()}
    assert not any(bad in name for name in names for bad in ("card", "cvv", "pan", "expiry"))
    body = {"method": "CARD", "card_number": "4111111111111111", "cvv": "123"}
    response = trip.client.post(f"{BOOKINGS}{pending}/pay/", body, format="json", HTTP_IDEMPOTENCY_KEY="k1")
    assert response.status_code == 201
    content = response.content.decode()
    assert "4111111111111111" not in content and "card_number" not in content and "cvv" not in content


