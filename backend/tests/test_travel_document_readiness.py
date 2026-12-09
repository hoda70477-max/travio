import datetime as dt

import pytest

from apps.travel_documents.models import TravelDocument
from apps.travel_documents.domain import VerificationStatus
from .helpers import BOOKINGS, bearer, book, make_user

pytestmark = pytest.mark.django_db

READINESS_URL = "/api/v1/travel-documents/readiness-check/"


def create_booking(trip):
    response = book(trip.client, trip.fare, trip.person)
    assert response.status_code == 201, response.content
    data = response.json()
    return data["id"], data["passengers"][0]["id"]


def run_check(client, booking_id, booking_passenger_id):
    return client.post(
        READINESS_URL,
        {
            "booking_id": str(booking_id),
            "booking_passenger_id": str(booking_passenger_id),
        },
        format="json",
    )


def test_readiness_reports_missing_passport(trip):
    booking_id, booking_passenger_id = create_booking(trip)

    response = run_check(trip.client, booking_id, booking_passenger_id)

    assert response.status_code == 200, response.content
    data = response.json()
    assert data["outcome"] == "ACTION_REQUIRED"
    assert data["findings"][0]["document_type"] == "PASSPORT"
    assert data["findings"][0]["status"] == "MISSING"
    assert data["is_simulated"] is True
    assert "does not check visa rules" in data["scope_note"]


def test_readiness_accepts_verified_valid_passport(trip):
    booking_id, booking_passenger_id = create_booking(trip)

    TravelDocument.objects.create(
        passenger=trip.person,
        document_type="PASSPORT",
        issuing_country="EG",
        expiry_date=dt.date(2032, 1, 1),
        verification_status=VerificationStatus.VERIFIED.value,
    )

    response = run_check(trip.client, booking_id, booking_passenger_id)

    assert response.status_code == 200, response.content
    data = response.json()
    assert data["outcome"] == "NO_DEMO_ISSUES_FOUND"
    assert data["findings"][0]["status"] == "OK"


def test_readiness_reports_expired_passport(trip):
    booking_id, booking_passenger_id = create_booking(trip)

    TravelDocument.objects.create(
        passenger=trip.person,
        document_type="PASSPORT",
        issuing_country="EG",
        expiry_date=dt.date(2025, 1, 1),
        verification_status=VerificationStatus.VERIFIED.value,
    )

    response = run_check(trip.client, booking_id, booking_passenger_id)

    assert response.status_code == 200, response.content
    data = response.json()
    assert data["outcome"] == "ACTION_REQUIRED"
    assert data["findings"][0]["status"] == "EXPIRED"


def test_readiness_reports_pending_verification(trip):
    booking_id, booking_passenger_id = create_booking(trip)

    TravelDocument.objects.create(
        passenger=trip.person,
        document_type="PASSPORT",
        issuing_country="EG",
        expiry_date=dt.date(2032, 1, 1),
        verification_status=VerificationStatus.PENDING.value,
    )

    response = run_check(trip.client, booking_id, booking_passenger_id)

    assert response.status_code == 200, response.content
    data = response.json()
    assert data["outcome"] == "PENDING_REVIEW"
    assert data["findings"][0]["status"] == "PENDING_VERIFICATION"


def test_readiness_does_not_expose_another_users_booking(trip, api):
    booking_id, booking_passenger_id = create_booking(trip)

    other_user = make_user("another-passenger@example.com")
    other_client = bearer(api, other_user)

    response = run_check(other_client, booking_id, booking_passenger_id)

    assert response.status_code == 404
