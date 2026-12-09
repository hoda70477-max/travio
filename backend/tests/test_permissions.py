import pytest

from apps.accounts.models import Role, User
from apps.airlines.models import Airline, AirlineStaff

from .helpers import PASSWORD, bearer, make_flight

pytestmark = pytest.mark.django_db

PORTAL = "/api/v1/airline/flights/"
ADMIN_AIRLINES = "/api/v1/admin/airlines/"


def status_for(client, url):
    return client.get(url).status_code


def test_airline_portal_role_matrix(api, passenger, admin_user, staff_a):
    assert status_for(api, PORTAL) == 401                       # anonymous
    assert status_for(bearer(api, passenger), PORTAL) == 403
    assert status_for(bearer(api, admin_user), PORTAL) == 403   # admins are not airline staff
    assert status_for(bearer(api, staff_a), PORTAL) == 200


def test_admin_area_role_matrix(api, passenger, admin_user, staff_a):
    assert status_for(api, ADMIN_AIRLINES) == 401
    assert status_for(bearer(api, passenger), ADMIN_AIRLINES) == 403
    assert status_for(bearer(api, staff_a), ADMIN_AIRLINES) == 403
    assert status_for(bearer(api, admin_user), ADMIN_AIRLINES) == 200


def test_staff_of_an_inactive_airline_loses_portal_access(api, staff_a, airline_a):
    airline_a.is_active = False
    airline_a.save()
    assert status_for(bearer(api, staff_a), PORTAL) == 403


def test_staff_user_without_an_airline_membership_is_denied(api):
    from .helpers import make_user
    orphan = make_user("orphan@example.com", Role.AIRLINE_STAFF)
    assert status_for(bearer(api, orphan), PORTAL) == 403


def test_staff_only_see_their_own_airlines_flights(api, staff_a, airline_a, airline_b, cai, dxb):
    mine = make_flight(airline_a, cai, dxb)
    theirs = make_flight(airline_b, cai, dxb)
    bearer(api, staff_a)
    listing = api.get(PORTAL).json()
    assert [f["id"] for f in listing["results"]] == [str(mine.id)]
    assert api.get(f"{PORTAL}{mine.id}/").status_code == 200
    assert api.get(f"{PORTAL}{theirs.id}/").status_code == 404


def test_staff_cannot_modify_another_airlines_flight(api, staff_a, airline_b, cai, dxb):
    theirs = make_flight(airline_b, cai, dxb)
    bearer(api, staff_a)
    assert api.patch(f"{PORTAL}{theirs.id}/", {"aircraft_type": "B737"}, format="json").status_code == 404
    assert api.post(f"{PORTAL}{theirs.id}/cancel/", {}, format="json").status_code == 404
    assert api.put(f"{PORTAL}{theirs.id}/fares/BUSINESS/", {}, format="json").status_code == 404
    theirs.refresh_from_db()
    assert theirs.status == "SCHEDULED" and theirs.aircraft_type == "A320"


def test_flights_cannot_be_deleted_through_the_api(api, staff_a, airline_a, cai, dxb):
    flight = make_flight(airline_a, cai, dxb)
    assert bearer(api, staff_a).delete(f"{PORTAL}{flight.id}/").status_code == 405


def test_admin_can_create_and_edit_airlines_but_not_delete(api, admin_user):
    bearer(api, admin_user)
    created = api.post(ADMIN_AIRLINES, {"code": "XC", "name": "Gamma Air", "country_code": "EG"}, format="json")
    assert created.status_code == 201, created.content
    url = f"{ADMIN_AIRLINES}{created.json()['id']}/"
    assert api.patch(url, {"is_active": False}, format="json").status_code == 200
    assert Airline.objects.get(code="XC").is_active is False
    assert api.delete(url).status_code == 405


def test_airline_code_must_be_unique_and_uppercase(api, admin_user, airline_a):
    bearer(api, admin_user)
    assert api.post(ADMIN_AIRLINES, {"code": "XA", "name": "Dup", "country_code": "EG"}, format="json").status_code == 400
    assert api.post(ADMIN_AIRLINES, {"code": "xc", "name": "Lower", "country_code": "EG"}, format="json").status_code == 400


def test_admin_creates_airline_staff_who_can_then_use_the_portal(api, admin_user, airline_a):
    bearer(api, admin_user)
    response = api.post(f"{ADMIN_AIRLINES}{airline_a.id}/staff/", {
        "email": "new.staff@example.com", "password": PASSWORD, "first_name": "New", "last_name": "Staff"}, format="json")
    assert response.status_code == 201, response.content
    user = User.objects.get(email="new.staff@example.com")
    assert user.role == Role.AIRLINE_STAFF
    assert AirlineStaff.objects.get(user=user).airline == airline_a
    api.credentials()
    login = api.post("/api/v1/auth/login/", {"email": user.email, "password": PASSWORD}, format="json")
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")
    assert api.get(PORTAL).status_code == 200


def test_airline_staff_creation_validates_the_password_and_is_admin_only(api, admin_user, passenger, airline_a):
    url = f"{ADMIN_AIRLINES}{airline_a.id}/staff/"
    payload = {"email": "x@example.com", "password": "12345678", "first_name": "X", "last_name": "Y"}
    assert bearer(api, admin_user).post(url, payload, format="json").status_code == 400
    assert bearer(api, passenger).post(url, {**payload, "password": PASSWORD}, format="json").status_code == 403


def test_public_airline_list_hides_inactive_airlines(api, airline_a, airline_b):
    airline_b.is_active = False
    airline_b.save()
    codes = [a["code"] for a in api.get("/api/v1/airlines/").json()["results"]]
    assert codes == ["XA"]
