import datetime as dt
import itertools
from decimal import Decimal

from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Role, User, UserProfile
from apps.airlines.models import AirlineStaff
from apps.catalog.models import BaggagePolicy, CabinClass, Fare, Flight

PASSWORD = "Str0ng-Passw0rd!x"
UTC = dt.timezone.utc
DEPARTURE = dt.datetime(2031, 3, 5, 8, 0, tzinfo=UTC)      # 10:00 local time in Cairo (UTC+2 in March)
_counter = itertools.count(100)


def make_user(email, role=Role.PASSENGER, **extra):
    user = User.objects.create_user(email=email, password=PASSWORD, first_name="Test", last_name="User",
                                    role=role, **extra)
    UserProfile.objects.create(user=user)
    return user


def make_staff(email, airline):
    user = make_user(email, Role.AIRLINE_STAFF)
    AirlineStaff.objects.create(user=user, airline=airline)
    return user


def bearer(client, user):
    token = RefreshToken.for_user(user).access_token
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


def make_flight(airline, origin, destination, departure=DEPARTURE, minutes=210, number=None, base="100.00",
                taxes="20.00", seats=100, cabin=CabinClass.ECONOMY, extra_kg="8.00", refundable=False, **extra):
    flight = Flight.objects.create(
        airline=airline, flight_number=number or f"{airline.code}{next(_counter)}", origin=origin,
        destination=destination, departure_at=departure, arrival_at=departure + dt.timedelta(minutes=minutes),
        aircraft_type="A320", **extra)
    add_fare(flight, cabin, base, taxes, seats, extra_kg, refundable)
    return flight


def add_fare(flight, cabin, base="100.00", taxes="20.00", seats=100, extra_kg="8.00", refundable=False):
    fare = Fare.objects.create(flight=flight, cabin_class=cabin, currency="USD", base_fare=Decimal(base),
                               taxes=Decimal(taxes), seats_total=seats, seats_available=seats,
                               is_refundable=refundable)
    BaggagePolicy.objects.create(
        fare=fare, cabin_bag_kg=7, checked_pieces_included=1, checked_kg_per_piece=23,
        extra_kg_price=None if extra_kg is None else Decimal(extra_kg), extra_piece_price=Decimal("45.00"))
    return fare


def flight_payload(**overrides):
    payload = {
        "flight_number": "XA101", "origin": "CAI", "destination": "DXB",
        "departure_at": "2031-03-05T08:00:00Z", "arrival_at": "2031-03-05T11:30:00Z", "aircraft_type": "A320",
        "fares": [{
            "cabin_class": "ECONOMY", "currency": "USD", "base_fare": "120.00", "taxes": "30.00",
            "seats_total": 150, "is_refundable": False,
            "baggage": {"cabin_bag_kg": 7, "checked_pieces_included": 1, "checked_kg_per_piece": 23,
                        "extra_kg_price": "8.00", "extra_piece_price": "45.00", "extra_price_certainty": "CONFIRMED"},
        }],
    }
    payload.update(overrides)
    return payload


def make_passenger(owner, first_name="Alex", last_name="Smith", date_of_birth=dt.date(1990, 1, 15), nationality="EG"):
    from apps.passengers.models import Passenger
    return Passenger.objects.create(owner=owner, first_name=first_name, last_name=last_name,
                                    date_of_birth=date_of_birth, nationality=nationality)


def booking_payload(fare, *people, **extra_items):
    """``people`` are Passenger objects; keyword args (extra_kg, extra_pieces) apply to every passenger."""
    return {"fare_id": str(fare.id), "payment_method": "CARD",
            "passengers": [{"passenger_id": str(p.id), **extra_items} for p in people]}


BOOKINGS = "/api/v1/bookings/"


def book(client, fare, *people, key=None, **extra_items):
    headers = {"HTTP_IDEMPOTENCY_KEY": key} if key else {}
    return client.post(BOOKINGS, booking_payload(fare, *people, **extra_items), format="json", **headers)


def pay(client, booking_id, key="pay-1", simulate=None, method="CARD"):
    body = {"method": method}
    if simulate:
        body["simulate"] = simulate
    return client.post(f"{BOOKINGS}{booking_id}/pay/", body, format="json", HTTP_IDEMPOTENCY_KEY=key)
