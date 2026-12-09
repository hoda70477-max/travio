import datetime as dt

import pytest

from apps.travel_documents.models import TravelDocument

from .helpers import bearer, make_passenger, make_user

pytestmark = pytest.mark.django_db

URL = "/api/v1/travel-documents/"


def document_payload(person, **overrides):
    return {
        "passenger": str(person.id),
        "document_type": "PASSPORT",
        "issuing_country": "EG",
        "expiry_date": "2999-05-20",
        **overrides,
    }


def test_travel_document_crud(api, passenger):
    person = make_passenger(passenger)
    bearer(api, passenger)

    created = api.post(URL, document_payload(person), format="json")
    assert created.status_code == 201, created.content

    document_id = created.json()["id"]
    assert created.json()["verification_status"] == "PENDING"

    detail = api.get(f"{URL}{document_id}/")
    assert detail.status_code == 200
    assert detail.json()["document_type"] == "PASSPORT"

    updated = api.patch(
        f"{URL}{document_id}/",
        {"issuing_country": "DE"},
        format="json",
    )
    assert updated.status_code == 200
    assert updated.json()["issuing_country"] == "DE"

    deleted = api.delete(f"{URL}{document_id}/")
    assert deleted.status_code == 204
    assert not TravelDocument.objects.filter(pk=document_id).exists()


def test_users_only_see_their_own_documents(api, passenger):
    other = make_user("other.documents@example.com")
    mine = make_passenger(passenger)
    theirs = make_passenger(other, first_name="Sam")

    my_document = TravelDocument.objects.create(
        passenger=mine,
        document_type="PASSPORT",
        issuing_country="EG",
        expiry_date=dt.date(2999, 5, 20),
    )
    their_document = TravelDocument.objects.create(
        passenger=theirs,
        document_type="PASSPORT",
        issuing_country="DE",
        expiry_date=dt.date(2999, 5, 20),
    )

    bearer(api, passenger)

    listing = api.get(URL)
    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()["results"]] == [
        str(my_document.id)
    ]

    other_url = f"{URL}{their_document.id}/"
    assert api.get(other_url).status_code == 404
    assert api.patch(
        other_url, {"issuing_country": "FR"}, format="json"
    ).status_code == 404
    assert api.delete(other_url).status_code == 404

    their_document.refresh_from_db()
    assert their_document.issuing_country == "DE"


def test_passenger_cannot_verify_their_own_document(api, passenger):
    person = make_passenger(passenger)
    bearer(api, passenger)

    response = api.post(
        URL,
        document_payload(person, verification_status="VERIFIED"),
        format="json",
    )

    assert response.status_code == 201, response.content
    document_id = response.json()["id"]

    assert response.json()["verification_status"] == "PENDING"

    updated = api.patch(
        f"{URL}{document_id}/",
        {"verification_status": "VERIFIED"},
        format="json",
    )

    assert updated.status_code == 200
    assert updated.json()["verification_status"] == "PENDING"


@pytest.mark.parametrize(
    "override",
    [
        {"document_type": "INVALID"},
        {"issuing_country": "USA"},
        {"issuing_country": "1A"},
        {"expiry_date": "2000-01-01"},
    ],
)
def test_invalid_document_data_is_rejected(api, passenger, override):
    person = make_passenger(passenger)

    response = bearer(api, passenger).post(
        URL,
        document_payload(person, **override),
        format="json",
    )

    assert response.status_code == 400, response.content
    assert not TravelDocument.objects.exists()


def test_passenger_cannot_add_document_for_another_users_passenger(
    api, passenger
):
    other = make_user("owner@example.com")
    theirs = make_passenger(other)

    response = bearer(api, passenger).post(
        URL,
        document_payload(theirs),
        format="json",
    )

    assert response.status_code == 400
    assert not TravelDocument.objects.exists()


def test_only_passenger_accounts_can_use_the_endpoint(
    api, staff_a, admin_user
):
    assert api.get(URL).status_code == 401
    assert bearer(api, staff_a).get(URL).status_code == 403
    assert bearer(api, admin_user).get(URL).status_code == 403
