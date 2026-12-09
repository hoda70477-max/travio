import pytest

from .helpers import bearer, book, make_flight, make_passenger, make_staff, make_user, pay

pytestmark = pytest.mark.django_db


@pytest.fixture
def two_airlines(trip, airline_b, cai, dxb, api, staff_a, admin_user):
    from types import SimpleNamespace
    booking_id = book(trip.client, trip.fare, trip.person).json()["id"]
    pay(trip.client, booking_id)
    other_flight = make_flight(airline_b, cai, dxb, number="XB500")
    user_b = make_user("b@example.com")
    pending_b = book(bearer(type(api)(), user_b), other_flight.fares.get(), make_passenger(user_b)).json()["id"]
    staff_b = make_staff("staff.b@example.com", airline_b)
    return SimpleNamespace(booking_id=booking_id, pending_b=pending_b, staff_a=bearer(type(api)(), staff_a),
                           staff_b=bearer(type(api)(), staff_b), admin=bearer(type(api)(), admin_user), trip=trip)


def test_airline_staff_see_only_their_own_airlines_paid_bookings(two_airlines):
    mine = two_airlines.staff_a.get("/api/v1/airline/bookings/").json()
    assert [b["id"] for b in mine["results"]] == [two_airlines.booking_id]
    assert two_airlines.staff_b.get("/api/v1/airline/bookings/").json()["count"] == 0     # B's only booking is unpaid
    assert two_airlines.staff_b.get(f"/api/v1/airline/bookings/{two_airlines.booking_id}/").status_code == 404


def test_airline_staff_do_not_receive_personal_details(two_airlines):
    entry = two_airlines.staff_a.get("/api/v1/airline/bookings/").json()["results"][0]
    passenger = entry["passengers"][0]
    assert passenger["ticket_number"].startswith("TRV-") and passenger["last_name"] == "Smith"
    assert "date_of_birth" not in passenger and "nationality" not in passenger
    assert "contact_email" not in entry and "user_email" not in entry and "price" not in entry


def test_administrators_can_monitor_every_booking(two_airlines):
    data = two_airlines.admin.get("/api/v1/admin/bookings/").json()
    assert data["count"] == 2 and all("user_email" in b for b in data["results"])
    pnr = two_airlines.trip.client.get(f"/api/v1/bookings/{two_airlines.booking_id}/").json()["pnr"]
    assert two_airlines.admin.get("/api/v1/admin/bookings/", {"pnr": pnr.lower()}).json()["count"] == 1
    assert two_airlines.admin.get("/api/v1/admin/bookings/", {"status": "CONFIRMED"}).json()["count"] == 1


def test_role_boundaries(two_airlines, api):
    passenger_client = two_airlines.trip.client
    for url in ("/api/v1/airline/bookings/", "/api/v1/admin/bookings/"):
        assert passenger_client.get(url).status_code == 403
        assert api.get(url).status_code in (401, 403)
    assert two_airlines.staff_a.get("/api/v1/admin/bookings/").status_code == 403
    assert two_airlines.admin.get("/api/v1/airline/bookings/").status_code == 403
