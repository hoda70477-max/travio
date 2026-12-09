import datetime as dt

import pytest

from apps.passengers.models import Passenger

from .helpers import bearer, book, make_passenger, make_user

pytestmark = pytest.mark.django_db
URL = "/api/v1/passengers/"
PAYLOAD = {"first_name": "Mona", "last_name": "El-Sayed", "date_of_birth": "1992-04-03", "nationality": "EG"}


def test_passenger_crud(api, passenger):
    bearer(api, passenger)
    created = api.post(URL, PAYLOAD, format="json")
    assert created.status_code == 201, created.content
    pid = created.json()["id"]
    assert api.get(f"{URL}{pid}/").json()["last_name"] == "El-Sayed"
    assert api.patch(f"{URL}{pid}/", {"nationality": "DE"}, format="json").json()["nationality"] == "DE"
    assert api.delete(f"{URL}{pid}/").status_code == 204
    assert not Passenger.objects.exists()


def test_names_are_normalised(api, passenger):
    response = bearer(api, passenger).post(URL, {**PAYLOAD, "first_name": "  Mona   Lisa "}, format="json")
    assert response.json()["first_name"] == "Mona Lisa"


def test_each_user_only_sees_their_own_passengers(api, passenger):
    other = make_user("other@example.com")
    mine, theirs = make_passenger(passenger), make_passenger(other, first_name="Sam")
    bearer(api, passenger)
    assert [p["id"] for p in api.get(URL).json()["results"]] == [str(mine.id)]
    assert api.get(f"{URL}{theirs.id}/").status_code == 404
    assert api.patch(f"{URL}{theirs.id}/", {"first_name": "Hacked"}, format="json").status_code == 404
    assert api.delete(f"{URL}{theirs.id}/").status_code == 404
    theirs.refresh_from_db()
    assert theirs.first_name == "Sam"


@pytest.mark.parametrize("override", [
    {"date_of_birth": "2999-01-01"}, {"date_of_birth": "1800-01-01"}, {"first_name": "R2D2"}, {"last_name": ""},
    {"nationality": "egypt"}, {"nationality": "eg"}, {"first_name": "<script>"},
])
def test_invalid_passenger_data_is_rejected(api, passenger, override):
    assert bearer(api, passenger).post(URL, {**PAYLOAD, **override}, format="json").status_code == 400


def test_duplicate_passenger_is_rejected(api, passenger):
    bearer(api, passenger)
    assert api.post(URL, PAYLOAD, format="json").status_code == 201
    assert api.post(URL, PAYLOAD, format="json").status_code == 400


def test_a_passenger_on_a_booking_cannot_be_deleted(trip):
    assert book(trip.client, trip.fare, trip.person).status_code == 201
    assert trip.client.delete(f"{URL}{trip.person.id}/").status_code == 409
    assert Passenger.objects.filter(pk=trip.person.pk).exists()


def test_only_passenger_accounts_can_use_the_endpoint(api, staff_a, admin_user):
    assert api.get(URL).status_code == 401
    assert bearer(api, staff_a).get(URL).status_code == 403
    assert bearer(api, admin_user).get(URL).status_code == 403
