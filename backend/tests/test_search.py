import datetime as dt
from decimal import Decimal

import pytest

from apps.pricing.domain import PassengerSelection, build_quote
from apps.pricing.rules import service_fee_rule

from .helpers import DEPARTURE, UTC, add_fare, make_flight

pytestmark = pytest.mark.django_db
SEARCH = "/api/v1/flights/search/"
BASE = {"origin": "CAI", "destination": "DXB", "date": "2031-03-05"}


@pytest.fixture
def flights(airline_a, airline_b, cai, dxb):
    cheap = make_flight(airline_a, cai, dxb, DEPARTURE, number="XA101", base="100.00", taxes="20.00")     # 10:00 local
    pricey = make_flight(airline_b, cai, dxb, DEPARTURE + dt.timedelta(hours=4), minutes=400,
                         number="XB201", base="300.00", taxes="20.00")                                    # 14:00 local
    return cheap, pricey


def search(api, **params):
    return api.get(SEARCH, {**BASE, **params})


def numbers(response):
    return [r["flight"]["flight_number"] for r in response.json()["results"]]


def test_search_returns_flights_with_an_itemised_simulated_quote(api, flights):
    response = search(api)
    assert response.status_code == 200, response.content
    assert numbers(response) == ["XA101", "XB201"]                          # cheapest first by default
    first = response.json()["results"][0]
    assert first["flight"]["stops"] == 0 and first["flight"]["is_simulated"] is True
    assert first["fare"]["cabin_class"] == "ECONOMY"
    quote = first["price_quote"]
    assert quote["is_simulated"] is True and quote["is_complete"] is True
    assert quote["total"] == "125.00"                                       # 100 + 20 + 5 service fee
    assert {line["certainty"] for line in quote["lines"]} == {"CONFIRMED"}


def test_quote_matches_the_pricing_engine_exactly(api, flights):
    expected = build_quote(currency="USD", base_fare_per_passenger="100.00", taxes_per_passenger="20.00",
                           baggage_policy=flights[0].fares.get().baggage.to_domain(),
                           selections=[PassengerSelection(), PassengerSelection()], service_fee_rule=service_fee_rule())
    response = search(api, passengers=2)
    assert Decimal(response.json()["results"][0]["price_quote"]["total"]) == expected.total == Decimal("250.00")


def test_search_dates_are_local_to_the_origin_airport(api, airline_a, cai, dxb):
    make_flight(airline_a, cai, dxb, dt.datetime(2031, 3, 5, 22, 30, tzinfo=UTC), number="XA301")   # 00:30 on 6 March in Cairo
    assert numbers(search(api, date="2031-03-05")) == []
    assert numbers(search(api, date="2031-03-06")) == ["XA301"]


def test_filters(api, flights):
    assert numbers(search(api, airline="XB")) == ["XB201"]
    assert numbers(search(api, airline="xa, xb")) == ["XA101", "XB201"]
    assert numbers(search(api, max_price="200")) == ["XA101"]                # per passenger, all-in
    assert numbers(search(api, min_price="200")) == ["XB201"]
    assert numbers(search(api, departure_after="12:00")) == ["XB201"]        # local time at origin
    assert numbers(search(api, departure_before="12:00")) == ["XA101"]


def test_sorting(api, flights):
    assert numbers(search(api, sort="-price")) == ["XB201", "XA101"]
    assert numbers(search(api, sort="duration")) == ["XA101", "XB201"]
    assert numbers(search(api, sort="-departure")) == ["XB201", "XA101"]


def test_cabin_selection(api, flights):
    assert numbers(search(api, cabin="BUSINESS")) == []
    add_fare(flights[1], "BUSINESS", base="900.00", taxes="50.00", seats=20)
    assert numbers(search(api, cabin="BUSINESS")) == ["XB201"]


def test_seat_availability_is_respected(api, flights):
    flights[0].fares.update(seats_available=1)
    assert numbers(search(api, passengers=1)) == ["XA101", "XB201"]
    assert numbers(search(api, passengers=2)) == ["XB201"]
    flights[1].fares.update(seats_available=0)
    assert numbers(search(api, passengers=1)) == ["XA101"]


def test_cancelled_and_inactive_airline_flights_are_hidden(api, flights, airline_b):
    flights[0].status = "CANCELLED"
    flights[0].save()
    assert numbers(search(api)) == ["XB201"]
    airline_b.is_active = False
    airline_b.save()
    assert numbers(search(api)) == []


def test_past_flights_are_not_offered(api, airline_a, cai, dxb):
    make_flight(airline_a, cai, dxb, dt.datetime(2020, 1, 1, 8, 0, tzinfo=UTC), number="XA999")
    assert numbers(search(api, date="2020-01-01")) == []


def test_pagination(api, flights):
    page = search(api, page_size=1).json()
    assert page["count"] == 2 and len(page["results"]) == 1 and page["next"] and page["previous"] is None
    assert search(api, page_size=1, page=2).status_code == 200
    assert search(api, page_size=1, page=3).status_code == 404


@pytest.mark.parametrize("params", [
    {"date": None}, {"origin": "ZZZ"}, {"origin": "CA"}, {"destination": "CAI"}, {"passengers": 0}, {"passengers": 10},
    {"cabin": "LUXURY"}, {"sort": "cheapest"}, {"min_price": "300", "max_price": "100"}, {"max_price": "-5"},
    {"departure_after": "late"}, {"date": "not-a-date"},
])
def test_invalid_search_parameters_return_400(api, flights, params):
    query = {**BASE, **params}
    query = {k: v for k, v in query.items() if v is not None}
    response = api.get(SEARCH, query)
    assert response.status_code == 400, query
    assert response["Content-Type"].startswith("application/problem+json")
    assert response.json()["errors"]


def test_search_is_public(api, flights):
    api.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")           # a bad token must not break a public endpoint
    assert search(api).status_code == 200


def test_flight_detail_lists_all_cabins_with_baggage_and_preview(api, flights):
    flight = flights[0]
    add_fare(flight, "BUSINESS", base="400.00", taxes="40.00", seats=10, extra_kg=None)
    body = api.get(f"/api/v1/flights/{flight.id}/").json()
    cabins = {f["cabin_class"]: f for f in body["fares"]}
    assert set(cabins) == {"ECONOMY", "BUSINESS"}
    assert cabins["ECONOMY"]["baggage"]["extra_kg_price"] == "8.00"
    assert cabins["BUSINESS"]["baggage"]["extra_kg_price"] is None           # airline price unavailable
    assert cabins["ECONOMY"]["price_preview"]["total"] == "125.00"
    assert body["departure_local"].startswith("2031-03-05T10:00:00+02:00")   # Cairo local time


def test_flight_detail_unknown_and_cancelled(api, flights):
    assert api.get("/api/v1/flights/00000000-0000-0000-0000-000000000000/").status_code == 404
    flights[0].status = "CANCELLED"
    flights[0].save()
    assert api.get(f"/api/v1/flights/{flights[0].id}/").json()["status"] == "CANCELLED"


def test_airport_search(api, cai, dxb):
    assert [a["iata_code"] for a in api.get("/api/v1/airports/", {"q": "cai"}).json()["results"]] == ["CAI"]
    assert [a["iata_code"] for a in api.get("/api/v1/airports/", {"q": "dubai"}).json()["results"]] == ["DXB"]
    assert api.get("/api/v1/airports/").json()["count"] == 2
