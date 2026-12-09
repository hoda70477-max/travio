"""Flight and fare write operations (used by the airline portal)."""
from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from apps.core.exceptions import Conflict

from .models import BaggagePolicy, DataSource, Fare, Flight, FlightStatus


def _save_fare(flight, data, existing=None):
    booked = (existing.seats_total - existing.seats_available) if existing else 0
    if data["seats_total"] < booked:
        raise ValidationError({"seats_total": [f"Cannot be lower than the {booked} seats already booked."]})
    fare = existing or Fare(flight=flight, cabin_class=data["cabin_class"])
    fare.currency = data["currency"]
    fare.base_fare = data["base_fare"]
    fare.taxes = data["taxes"]
    fare.seats_total = data["seats_total"]
    fare.seats_available = data["seats_total"] - booked
    fare.is_refundable = data["is_refundable"]
    fare.save()
    BaggagePolicy.objects.update_or_create(fare=fare, defaults=dict(data["baggage"]))
    return fare


@transaction.atomic
def create_flight(*, airline, data):
    try:
        flight = Flight.objects.create(
            airline=airline, flight_number=data["flight_number"], origin=data["origin"],
            destination=data["destination"], departure_at=data["departure_at"], arrival_at=data["arrival_at"],
            aircraft_type=data.get("aircraft_type", ""), data_source=DataSource.SIMULATED,
        )
    except IntegrityError as exc:
        raise Conflict("A flight with this number and departure time already exists.") from exc
    for fare_data in data["fares"]:
        _save_fare(flight, fare_data)
    return flight


def _require_scheduled(flight):
    if flight.status != FlightStatus.SCHEDULED:
        raise Conflict(f"Only scheduled flights can be changed (this flight is {flight.status}).")


@transaction.atomic
def update_flight(flight, data):
    _require_scheduled(flight)
    for field in ("departure_at", "arrival_at", "aircraft_type"):
        if field in data:
            setattr(flight, field, data[field])
    flight.save()
    return flight


@transaction.atomic
def upsert_fare(flight, data):
    _require_scheduled(flight)
    existing = Fare.objects.select_for_update().filter(flight=flight, cabin_class=data["cabin_class"]).first()
    return _save_fare(flight, data, existing)


@transaction.atomic
def cancel_flight(flight, reason=""):
    """Mark a flight cancelled. The API layer then calls servicing.disrupt_flight_bookings in the same transaction."""
    _require_scheduled(flight)
    flight.status = FlightStatus.CANCELLED
    flight.cancellation_reason = reason
    flight.save(update_fields=["status", "cancellation_reason", "updated_at"])
    return flight
