import pytest

from apps.bookings.models import Booking
from apps.catalog.models import Fare
from apps.notifications.models import Notification
from apps.payments.models import Payment
from apps.servicing.models import CancellationRequest

from .helpers import BOOKINGS, bearer, book, make_flight, make_passenger, make_user, pay

pytestmark = pytest.mark.django_db
PORTAL = "/api/v1/airline/flights/"


@pytest.fixture
def scene(api, airline_a, cai, dxb, staff_a):
    """Flight XA500 with a confirmed booking (Ann), an unpaid booking (Ben), plus a confirmed booking on another flight (Cy)."""
    from types import SimpleNamespace
    flight = make_flight(airline_a, cai, dxb, seats=5, number="XA500", refundable=True)
    other_flight = make_flight(airline_a, cai, dxb, seats=5, number="XA501", refundable=True)
    people = {}
    for name in ("ann", "ben", "cy"):
        user = make_user(f"{name}@example.com")
        people[name] = SimpleNamespace(user=user, client=bearer(type(api)(), user), person=make_passenger(user))
    ann = book(people["ann"].client, flight.fares.get(), people["ann"].person).json()["id"]
    pay(people["ann"].client, ann)
    ben = book(people["ben"].client, flight.fares.get(), people["ben"].person).json()["id"]
    cy = book(people["cy"].client, other_flight.fares.get(), people["cy"].person).json()["id"]
    pay(people["cy"].client, cy)
    return SimpleNamespace(flight=flight, people=people, ann=ann, ben=ben, cy=cy, staff=bearer(type(api)(), staff_a))


def cancel_flight(scene, reason="Aircraft unavailable"):
    return scene.staff.post(f"{PORTAL}{scene.flight.id}/cancel/", {"reason": reason}, format="json")


def test_airline_cancellation_updates_every_affected_booking(scene):
    response = cancel_flight(scene)
    assert response.status_code == 200, response.content
    assert response.json()["disruption"] == {"bookings_disrupted": 1, "unpaid_bookings_cancelled": 1}
    assert Booking.objects.get(pk=scene.ann).status == "DISRUPTED"
    assert Booking.objects.get(pk=scene.ben).status == "CANCELLED"
    assert Booking.objects.get(pk=scene.cy).status == "CONFIRMED"               # a different flight is untouched


def test_affected_passengers_are_notified_and_unaffected_ones_are_not(scene):
    cancel_flight(scene)
    for name in ("ann", "ben"):
        notes = Notification.objects.filter(user=scene.people[name].user, kind="FLIGHT_CANCELLED")
        assert notes.count() == 1 and "XA500" in notes[0].title
    assert not Notification.objects.filter(user=scene.people["cy"].user, kind="FLIGHT_CANCELLED").exists()


def test_a_full_refund_request_is_prepared_for_paid_passengers(scene):
    cancel_flight(scene)
    request = CancellationRequest.objects.get(booking_id=scene.ann)
    assert request.initiated_by == "AIRLINE" and request.status == "AWAITING_DECISION"
    assert str(request.total_refund) == "128.13" and str(request.airline_penalty) == "0.00"
    assert not CancellationRequest.objects.filter(booking_id=scene.cy).exists()


def test_the_disrupted_passenger_sees_the_full_refund_option(scene):
    cancel_flight(scene)
    ann = scene.people["ann"].client
    detail = ann.get(f"{BOOKINGS}{scene.ann}/").json()
    assert detail["status"] == "DISRUPTED" and detail["can_cancel"] is True
    estimate = ann.get(f"{BOOKINGS}{scene.ann}/cancellation-estimate/").json()
    assert estimate["initiated_by"] == "AIRLINE" and estimate["airline_penalty"] == "0.00"
    assert estimate["platform_fee"] == "0.00" and estimate["total_refund"] == "128.13"      # everything paid comes back
    assert estimate["ancillary_refund"] == "8.13"                                            # service + payment fees


def test_accepting_the_refund_completes_the_same_request(scene):
    cancel_flight(scene)
    ann = scene.people["ann"].client
    response = ann.post(f"{BOOKINGS}{scene.ann}/cancel/", {"reason": "Refund please", "expected_total_refund": "128.13"}, format="json")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == "CANCELLED"
    assert CancellationRequest.objects.filter(booking_id=scene.ann).count() == 1      # not duplicated
    assert body["cancellation_requests"][0]["status"] == "COMPLETED"
    assert body["cancellation_requests"][0]["refund"]["amount"] == "128.13"
    assert Payment.objects.get(booking_id=scene.ann).status == "REFUNDED"
    assert [h["to_status"] for h in body["history"]] == ["PENDING_PAYMENT", "CONFIRMED", "DISRUPTED", "CANCELLED"]


def test_a_disrupted_booking_cannot_be_paid_or_cancelled_with_the_wrong_amount(scene):
    cancel_flight(scene)
    ann = scene.people["ann"].client
    assert ann.post(f"{BOOKINGS}{scene.ann}/cancel/", {"expected_total_refund": "95.00"}, format="json").status_code == 409
    assert pay(ann, scene.ann, key="late").status_code == 409


def test_cancelling_a_flight_nobody_booked_still_works(api, staff_a, airline_a, cai, dxb):
    empty = make_flight(airline_a, cai, dxb, number="XA620")
    response = bearer(api, staff_a).post(f"{PORTAL}{empty.id}/cancel/", {}, format="json")
    assert response.status_code == 200 and response.json()["disruption"] == {"bookings_disrupted": 0, "unpaid_bookings_cancelled": 0}


def test_cancelling_twice_is_rejected_and_does_not_disrupt_again(scene):
    assert cancel_flight(scene).status_code == 200
    assert cancel_flight(scene).status_code == 409
    assert CancellationRequest.objects.filter(booking_id=scene.ann).count() == 1
