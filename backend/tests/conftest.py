import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.airlines.models import Airline
from apps.catalog.models import Airport

from .helpers import make_staff, make_user


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def csrf_api():
    """A client that really enforces CSRF, like a browser would."""
    return APIClient(enforce_csrf_checks=True)


@pytest.fixture
def passenger(db):
    return make_user("pat@example.com")


@pytest.fixture
def admin_user(db):
    return make_user("root@example.com", Role.ADMIN)


@pytest.fixture
def airline_a(db):
    return Airline.objects.create(code="XA", name="Alpha Air", country_code="EG")


@pytest.fixture
def airline_b(db):
    return Airline.objects.create(code="XB", name="Beta Air", country_code="DE")


@pytest.fixture
def staff_a(airline_a):
    return make_staff("staff.a@example.com", airline_a)


@pytest.fixture
def staff_b(airline_b):
    return make_staff("staff.b@example.com", airline_b)


@pytest.fixture
def cai(db):
    return Airport.objects.create(iata_code="CAI", name="Cairo International", city="Cairo",
                                  country_code="EG", timezone="Africa/Cairo")


@pytest.fixture
def dxb(db):
    return Airport.objects.create(iata_code="DXB", name="Dubai International", city="Dubai",
                                  country_code="AE", timezone="Asia/Dubai")


@pytest.fixture
def trip(api, passenger, airline_a, cai, dxb):
    """A bookable flight (5 economy seats, 100.00 + 20.00 taxes) and a saved traveller, signed in."""
    from types import SimpleNamespace
    from .helpers import bearer, make_flight, make_passenger
    flight = make_flight(airline_a, cai, dxb, seats=5, number="XA500", refundable=True)
    return SimpleNamespace(client=bearer(api, passenger), user=passenger, flight=flight, fare=flight.fares.get(),
                           person=make_passenger(passenger))


@pytest.fixture
def confirmed(trip):
    """A paid, confirmed booking on ``trip``. Returns its id."""
    from .helpers import book, pay
    booking_id = book(trip.client, trip.fare, trip.person).json()["id"]
    assert pay(trip.client, booking_id).status_code == 201
    return booking_id
