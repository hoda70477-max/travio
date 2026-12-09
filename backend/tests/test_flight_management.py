import pytest

from apps.catalog.models import Fare, Flight

from .helpers import bearer, flight_payload, make_flight

pytestmark = pytest.mark.django_db
PORTAL = "/api/v1/airline/flights/"


@pytest.fixture
def staff_client(api, staff_a, cai, dxb):
    return bearer(api, staff_a)


def create(client, **overrides):
    return client.post(PORTAL, flight_payload(**overrides), format="json")


def test_create_flight_with_fares_and_baggage(staff_client, airline_a):
    response = create(staff_client)
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["airline"]["code"] == "XA"                       # taken from the staff account, not the payload
    assert body["flight_number"] == "XA101"
    assert body["duration_minutes"] == 210 and body["stops"] == 0
    assert body["data_source"] == "SIMULATED" and body["is_simulated"] is True
    fare = body["fares"][0]
    assert fare["seats_available"] == 150
    assert fare["baggage"]["extra_kg_price"] == "8.00"
    assert fare["price_preview"]["total"] == "155.00"            # 120 + 30 + 5.00 service fee, from the pricing engine
    assert Flight.objects.get(flight_number="XA101").airline == airline_a


def test_flight_number_must_match_the_staff_members_airline(staff_client):
    response = create(staff_client, flight_number="XB101")
    assert response.status_code == 400 and "flight_number" in response.json()["errors"]
    assert create(staff_client, flight_number="BAD").status_code == 400


def test_arrival_must_follow_departure(staff_client):
    response = create(staff_client, arrival_at="2031-03-05T07:00:00Z")
    assert response.status_code == 400 and "arrival_at" in response.json()["errors"]


def test_origin_and_destination_must_differ_and_exist(staff_client):
    assert "destination" in create(staff_client, destination="CAI").json()["errors"]
    assert "origin" in create(staff_client, origin="ZZZ").json()["errors"]


def test_duplicate_flight_is_a_conflict(staff_client):
    assert create(staff_client).status_code == 201
    response = create(staff_client)
    assert response.status_code == 409
    assert response["Content-Type"].startswith("application/problem+json")
    assert Flight.objects.count() == 1


def test_fares_are_required_and_cabins_unique(staff_client):
    assert "fares" in create(staff_client, fares=[]).json()["errors"]
    fare = flight_payload()["fares"][0]
    assert create(staff_client, fares=[fare, fare]).status_code == 400


def test_negative_prices_are_rejected(staff_client):
    fare = {**flight_payload()["fares"][0], "base_fare": "-1.00"}
    assert create(staff_client, fares=[fare]).status_code == 400


def test_an_invalid_fare_creates_nothing(staff_client):
    fare = {**flight_payload()["fares"][0], "seats_total": 0}
    assert create(staff_client, fares=[fare]).status_code == 400
    assert Flight.objects.count() == 0 and Fare.objects.count() == 0


def test_patch_updates_times_and_validates_them(staff_client, airline_a, cai, dxb):
    flight = make_flight(airline_a, cai, dxb)
    url = f"{PORTAL}{flight.id}/"
    ok = staff_client.patch(url, {"arrival_at": "2031-03-05T13:00:00Z"}, format="json")
    assert ok.status_code == 200 and ok.json()["duration_minutes"] == 300
    bad = staff_client.patch(url, {"arrival_at": "2031-03-05T07:00:00Z"}, format="json")
    assert bad.status_code == 400


def test_put_on_the_flight_itself_is_not_offered(staff_client, airline_a, cai, dxb):
    flight = make_flight(airline_a, cai, dxb)
    assert staff_client.put(f"{PORTAL}{flight.id}/", {}, format="json").status_code == 405


def test_fare_upsert_adds_and_replaces_a_cabin(staff_client, airline_a, cai, dxb):
    flight = make_flight(airline_a, cai, dxb)
    body = flight_payload()["fares"][0]
    body.pop("cabin_class")
    added = staff_client.put(f"{PORTAL}{flight.id}/fares/BUSINESS/", {**body, "base_fare": "400.00"}, format="json")
    assert added.status_code == 200, added.content
    assert {f["cabin_class"] for f in added.json()["fares"]} == {"ECONOMY", "BUSINESS"}
    replaced = staff_client.put(f"{PORTAL}{flight.id}/fares/BUSINESS/", {**body, "base_fare": "450.00"}, format="json")
    assert replaced.status_code == 200
    assert Fare.objects.get(flight=flight, cabin_class="BUSINESS").base_fare == 450
    assert Fare.objects.filter(flight=flight, cabin_class="BUSINESS").count() == 1


def test_fare_upsert_never_drops_seats_below_what_is_already_booked(staff_client, airline_a, cai, dxb):
    flight = make_flight(airline_a, cai, dxb, seats=150)
    Fare.objects.filter(flight=flight).update(seats_available=100)      # 50 seats booked
    body = flight_payload()["fares"][0]
    body.pop("cabin_class")
    url = f"{PORTAL}{flight.id}/fares/ECONOMY/"
    too_small = staff_client.put(url, {**body, "seats_total": 40}, format="json")
    assert too_small.status_code == 400 and "seats_total" in too_small.json()["errors"]
    bigger = staff_client.put(url, {**body, "seats_total": 200}, format="json")
    assert bigger.status_code == 200
    fare = Fare.objects.get(flight=flight)
    assert (fare.seats_total, fare.seats_available) == (200, 150)       # the 50 booked seats are preserved


def test_fare_upsert_input_validation(staff_client, airline_a, cai, dxb):
    flight = make_flight(airline_a, cai, dxb)
    body = flight_payload()["fares"][0]
    body.pop("cabin_class")
    assert staff_client.put(f"{PORTAL}{flight.id}/fares/LUXURY/", body, format="json").status_code == 400
    assert staff_client.put(f"{PORTAL}{flight.id}/fares/ECONOMY/", [1, 2], format="json").status_code == 400


def test_cancel_flight(staff_client, airline_a, cai, dxb):
    flight = make_flight(airline_a, cai, dxb)
    response = staff_client.post(f"{PORTAL}{flight.id}/cancel/", {"reason": "Aircraft unavailable"}, format="json")
    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"
    assert response.json()["cancellation_reason"] == "Aircraft unavailable"


def test_a_cancelled_flight_can_no_longer_be_changed(staff_client, airline_a, cai, dxb):
    flight = make_flight(airline_a, cai, dxb)
    url = f"{PORTAL}{flight.id}/"
    assert staff_client.post(f"{url}cancel/", {}, format="json").status_code == 200
    assert staff_client.post(f"{url}cancel/", {}, format="json").status_code == 409
    assert staff_client.patch(url, {"aircraft_type": "B737"}, format="json").status_code == 409
    body = flight_payload()["fares"][0]
    body.pop("cabin_class")
    assert staff_client.put(f"{url}fares/ECONOMY/", body, format="json").status_code == 409


def test_list_is_paginated(staff_client, airline_a, cai, dxb):
    import datetime as dt
    from .helpers import DEPARTURE
    for i in range(3):
        make_flight(airline_a, cai, dxb, departure=DEPARTURE + dt.timedelta(days=i))
    page = staff_client.get(PORTAL, {"page_size": 2}).json()
    assert page["count"] == 3 and len(page["results"]) == 2 and page["next"]
