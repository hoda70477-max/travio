"""Needs a real PostgreSQL (row locks). Skipped on SQLite. Run: $env:TRAVIO_TEST_DB='postgres'; pytest tests/test_concurrency.py"""
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import connection

from apps.bookings import services
from apps.catalog.models import Fare
from apps.core.exceptions import Conflict

from .helpers import make_flight, make_passenger, make_user

pytestmark = pytest.mark.skipif(connection.vendor != "postgresql", reason="row-level locking needs PostgreSQL")


@pytest.mark.django_db(transaction=True)
def test_the_last_seat_can_only_be_booked_once(airline_a, cai, dxb):
    fare = make_flight(airline_a, cai, dxb, seats=1, number="XA800").fares.get()
    users = [make_user(f"racer{i}@example.com") for i in range(8)]
    people = [make_passenger(u) for u in users]

    def attempt(index):
        try:
            services.create_booking(user=users[index], fare_id=fare.id,
                                    items=[{"passenger_id": people[index].id, "extra_kg": 0, "extra_pieces": 0}],
                                    payment_method="CARD", contact_email=users[index].email)
            return "booked"
        except Conflict:
            return "sold out"
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(8)))
    assert results.count("booked") == 1 and results.count("sold out") == 7
    assert Fare.objects.get(pk=fare.pk).seats_available == 0
