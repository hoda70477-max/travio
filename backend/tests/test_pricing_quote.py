import pytest

from .helpers import make_flight

pytestmark = pytest.mark.django_db
QUOTE = "/api/v1/pricing/quote/"


@pytest.fixture
def fare(airline_a, cai, dxb):
    return make_flight(airline_a, cai, dxb).fares.get()


def quote(api, fare, passengers=({},), **extra):
    return api.post(QUOTE, {"fare_id": str(fare.id), "passengers": list(passengers), **extra}, format="json")


def test_quote_with_payment_method_includes_every_fee(api, fare):
    response = quote(api, fare, passengers=({"extra_kg": 10},), payment_method="CARD")
    assert response.status_code == 200, response.content
    body = response.json()
    types = {line["line_type"] for line in body["lines"]}
    assert types == {"BASE_FARE", "TAXES", "EXTRA_BAGGAGE", "SERVICE_FEE", "PAYMENT_FEE"}
    assert body["total"] == "210.13"                      # 100 + 20 + 80 + 5 service = 205; card fee 2.5% = 5.13
    assert body["is_complete"] is True and body["is_simulated"] is True and body["payment_fee_included"] is True


def test_quote_without_a_payment_method_says_the_payment_fee_is_still_to_come(api, fare):
    body = quote(api, fare).json()
    assert body["total"] == "125.00" and body["payment_fee_included"] is False
    assert "payment fee" in body["note"].lower()


def test_quote_is_public(api, fare):
    api.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")
    assert quote(api, fare).status_code == 200


def test_unavailable_baggage_price_is_flagged_and_not_added_to_the_total(api, airline_a, cai, dxb):
    fare = make_flight(airline_a, cai, dxb, extra_kg=None, number="XA777").fares.get()
    body = quote(api, fare, passengers=({"extra_kg": 5},)).json()
    assert body["is_complete"] is False
    unavailable = [l for l in body["lines"] if l["certainty"] == "UNAVAILABLE"]
    assert len(unavailable) == 1 and unavailable[0]["amount"] is None
    assert body["total"] == "125.00"


def test_client_supplied_prices_are_ignored(api, fare):
    body = quote(api, fare, total="1.00", base_fare="1.00").json()
    assert body["total"] == "125.00"


@pytest.mark.parametrize("passengers", [[], [{}] * 10, [{"extra_kg": -1}], [{"extra_pieces": 99}]])
def test_invalid_quote_requests(api, fare, passengers):
    assert quote(api, fare, passengers=passengers).status_code == 400


def test_unknown_fare(api):
    assert api.post(QUOTE, {"fare_id": "00000000-0000-0000-0000-000000000000", "passengers": [{}]}, format="json").status_code == 404
