import datetime as dt
import io

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.airlines.models import Airline, AirlineStaff
from apps.catalog.models import Airport, Fare, Flight

from .helpers import DEPARTURE, PASSWORD, add_fare, make_flight

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------- platform
def test_health_endpoint(api):
    response = api.get("/api/v1/health/")
    assert response.status_code == 200 and response.json() == {"status": "ok", "database": "ok"}


def test_openapi_schema_is_generated_and_lists_the_main_endpoints(api):
    response = api.get("/api/v1/schema/")
    assert response.status_code == 200
    text = response.content.decode()
    for path in ("/api/v1/flights/search/", "/api/v1/auth/login/", "/api/v1/airline/flights/"):
        assert path in text


def test_unknown_route_returns_a_json_problem_404(api):
    response = api.get("/api/v1/nothing-here/")
    assert response.status_code == 404
    assert response["Content-Type"].startswith("application/problem+json")


def test_no_model_changes_are_missing_a_migration():
    out = io.StringIO()
    try:
        call_command("makemigrations", "--check", "--dry-run", stdout=out)
    except SystemExit:
        pytest.fail(f"Models changed without a migration. Run: python manage.py makemigrations\n{out.getvalue()}")


# ---------------------------------------------------------------- database constraints
def test_email_is_unique_regardless_of_case(db):
    User.objects.create_user(email="A@Example.com", password="x", first_name="A", last_name="B")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(email="a@example.com", password="x", first_name="A", last_name="B")


def test_flight_constraints(airline_a, cai, dxb):
    import datetime as dt
    kwargs = dict(airline=airline_a, flight_number="XA1", origin=cai, destination=dxb, departure_at=DEPARTURE,
                  arrival_at=DEPARTURE + dt.timedelta(hours=3))
    Flight.objects.create(**kwargs)
    with pytest.raises(IntegrityError), transaction.atomic():
        Flight.objects.create(**kwargs)                                              # same airline/number/departure
    with pytest.raises(IntegrityError), transaction.atomic():
        Flight.objects.create(**{**kwargs, "flight_number": "XA2", "arrival_at": DEPARTURE})      # arrives too early
    with pytest.raises(IntegrityError), transaction.atomic():
        Flight.objects.create(**{**kwargs, "flight_number": "XA3", "destination": cai})           # same airport


def test_fare_constraints(airline_a, cai, dxb):
    flight = make_flight(airline_a, cai, dxb)
    with pytest.raises(IntegrityError), transaction.atomic():
        add_fare(flight, "ECONOMY")                                                  # cabin already exists
    with pytest.raises(IntegrityError), transaction.atomic():
        Fare.objects.create(flight=flight, cabin_class="BUSINESS", base_fare=1, taxes=1, seats_total=5, seats_available=6)


def test_airports_and_airlines_cannot_be_deleted_while_referenced(airline_a, cai, dxb):
    from django.db.models import ProtectedError
    make_flight(airline_a, cai, dxb)
    with pytest.raises(ProtectedError):
        cai.delete()
    with pytest.raises(ProtectedError):
        airline_a.delete()


# ---------------------------------------------------------------- seed command
def seed(*extra):
    call_command("seed_demo", "--days", "2", "--password", PASSWORD, "--force", *extra, stdout=io.StringIO())


def test_seed_demo_creates_complete_simulated_data(api):
    seed()
    assert Airport.objects.count() == 20 and Airline.objects.count() == 8
    assert AirlineStaff.objects.count() == 8
    assert Flight.objects.count() > 100
    assert not Fare.objects.filter(baggage__isnull=True).exists()
    assert set(Flight.objects.values_list("data_source", flat=True)) == {"SIMULATED"}
    tomorrow = (timezone.now() + dt.timedelta(days=1)).date().isoformat()
    response = api.get("/api/v1/flights/search/", {"origin": "CAI", "destination": "DXB", "date": tomorrow})
    assert response.status_code == 200 and response.json()["count"] >= 1
    login = api.post("/api/v1/auth/login/", {"email": "passenger@travio.demo", "password": PASSWORD}, format="json")
    assert login.status_code == 200


def test_seed_demo_is_idempotent():
    seed()
    flights, users = Flight.objects.count(), User.objects.count()
    seed()
    assert (Flight.objects.count(), User.objects.count()) == (flights, users)


def test_seed_demo_refuses_to_run_without_force_when_debug_is_off():
    with pytest.raises(CommandError):
        call_command("seed_demo", "--days", "1", stdout=io.StringIO())
