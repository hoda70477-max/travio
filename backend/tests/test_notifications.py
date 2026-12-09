import pytest

from apps.notifications.models import Notification

from .helpers import bearer, book, make_user, pay

pytestmark = pytest.mark.django_db
URL = "/api/v1/notifications/"


@pytest.fixture
def with_notifications(trip):
    booking_id = book(trip.client, trip.fare, trip.person).json()["id"]
    pay(trip.client, booking_id, key="a", simulate="DECLINED")
    pay(trip.client, booking_id, key="b")
    return trip


def test_notifications_list_newest_first_and_is_paginated(with_notifications):
    data = with_notifications.client.get(URL).json()
    assert data["count"] == 2 and [n["kind"] for n in data["results"]] == ["BOOKING_CONFIRMED", "PAYMENT_FAILED"]
    assert data["results"][0]["booking_id"] is not None and data["results"][0]["is_read"] is False


def test_unread_filter_and_mark_read(with_notifications):
    client = with_notifications.client
    first = client.get(URL).json()["results"][0]["id"]
    assert client.post(f"{URL}{first}/read/").json()["is_read"] is True
    assert client.get(URL, {"unread": "1"}).json()["count"] == 1


def test_mark_all_read(with_notifications):
    client = with_notifications.client
    assert client.post(f"{URL}read-all/").status_code == 204
    assert client.get(URL, {"unread": "1"}).json()["count"] == 0


def test_notifications_are_private(with_notifications, api):
    note = Notification.objects.first()
    other = bearer(type(api)(), make_user("other@example.com"))
    assert other.get(URL).json()["count"] == 0
    assert other.get(f"{URL}{note.id}/").status_code == 404
    assert other.post(f"{URL}{note.id}/read/").status_code == 404
    note.refresh_from_db()
    assert note.is_read is False


def test_authentication_is_required(api):
    assert api.get(URL).status_code == 401
