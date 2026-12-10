"""Create SIMULATED demo data: airports, fictional airlines, flights, fares and demo users.

Safe to re-run: existing rows are kept and only missing flights are added.
Refuses to run when DEBUG is off unless --force is given (so it cannot pollute a real database by accident).
"""
import secrets
from datetime import timedelta
from itertools import groupby

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role, User, UserProfile
from apps.airlines.models import Airline, AirlineStaff
from apps.catalog import seed_data
from apps.catalog.models import Airport, BaggagePolicy, DataSource, Fare, Flight, FlightSeat, FlightSeat

PASSENGER_EMAIL = "passenger@travio.demo"
ADMIN_EMAIL = "admin@travio.demo"


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30, help="Days of flights to generate (default 30).")
        parser.add_argument("--password", default=None,
                            help="Password for NEW demo accounts. A random one is printed if omitted.")
        parser.add_argument("--force", action="store_true", help="Allow running when DEBUG is off.")

    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError("Refusing to seed demo data while DEBUG is off. Use --force on a throwaway database only.")
        if options["days"] < 1:
            raise CommandError("--days must be at least 1.")
        password = options["password"] or secrets.token_urlsafe(12)
        generated = options["password"] is None

        with transaction.atomic():
            airports = self._airports()
            airlines = self._airlines()
            created_users = self._users(airlines, password)
            added = self._flights(airports, airlines, options["days"])
            seats_added = self._seats()
            added_seats = self._ensure_seats()

        self.stdout.write(self.style.SUCCESS(
            f"Seeded: {len(airports)} airports, {len(airlines)} airlines, {added} new flights, "
            f"{added_seats} new seats. "
            f"All data is SIMULATED; the airlines are fictional."))
        if created_users:
            self.stdout.write(f"Created {created_users} demo account(s): {ADMIN_EMAIL}, {PASSENGER_EMAIL}, "
                              f"staff.<airline code>@travio.demo (e.g. staff.x1@travio.demo)")
            self.stdout.write(f"Password for new demo accounts: {password}" + ("  (generated; shown once)" if generated else ""))
        else:
            self.stdout.write("Demo accounts already existed; their passwords were not changed.")

    def _airports(self):
        result = {}
        for a in seed_data.AIRPORTS:
            obj, _ = Airport.objects.update_or_create(iata_code=a.code, defaults={
                "name": a.name, "city": a.city, "country_code": a.country_code, "timezone": a.timezone})
            result[a.code] = obj
        return result

    def _airlines(self):
        result = {}
        for a in seed_data.AIRLINES:
            obj, _ = Airline.objects.update_or_create(code=a.code, defaults={
                "name": a.name, "country_code": a.country_code, "is_active": True})
            result[a.code] = obj
        return result

    def _users(self, airlines, password):
        created = 0
        specs = [(ADMIN_EMAIL, Role.ADMIN, "Demo", "Admin", None), (PASSENGER_EMAIL, Role.PASSENGER, "Demo", "Passenger", None)]
        specs += [(f"staff.{code.lower()}@travio.demo", Role.AIRLINE_STAFF, "Staff", code, airline)
                  for code, airline in airlines.items()]
        for email, role, first, last, airline in specs:
            user, was_created = User.objects.get_or_create(email=email, defaults={
                "first_name": first, "last_name": last, "role": role, "is_staff": role == Role.ADMIN})
            if was_created:
                user.set_password(password)
                user.save(update_fields=["password"])
                created += 1
            UserProfile.objects.get_or_create(user=user)
            if airline is not None:
                AirlineStaff.objects.get_or_create(user=user, defaults={"airline": airline})
        return created

    def _ensure_seats(self):
        """Create missing simulated seats for every fare, safely and idempotently."""
        pending = []
        created = 0

        fares = Fare.objects.order_by("flight_id", "cabin_class").iterator(chunk_size=1000)

        for flight_id, flight_fares in groupby(fares, key=lambda fare: fare.flight_id):
            existing_numbers = set(
                FlightSeat.objects.filter(flight_id=flight_id)
                .values_list("seat_number", flat=True)
            )
            row_offset = 0

            for fare in flight_fares:
                row_count = (fare.seats_total + 5) // 6

                if row_offset + row_count > 999:
                    raise CommandError(
                        f"Flight {flight_id} needs more than 999 seat rows."
                    )

                for index in range(fare.seats_total):
                    row_number = row_offset + (index // 6) + 1
                    letter = "ABCDEF"[index % 6]
                    seat_number = f"{row_number}{letter}"

                    if seat_number in existing_numbers:
                        continue

                    pending.append(FlightSeat(
                        flight_id=flight_id,
                        cabin_class=fare.cabin_class,
                        seat_number=seat_number,
                        row_number=row_number,
                        seat_letter=letter,
                    ))
                    existing_numbers.add(seat_number)

                    if len(pending) >= 2000:
                        FlightSeat.objects.bulk_create(pending, batch_size=1000)
                        created += len(pending)
                        pending.clear()

                row_offset += row_count

        if pending:
            FlightSeat.objects.bulk_create(pending, batch_size=1000)
            created += len(pending)

        return created
    def _seats(self):
        """Create deterministic demo seat inventory without deleting existing seats."""
        columns = "ABCDEF"
        cabin_order = {
            "FIRST": 0,
            "BUSINESS": 1,
            "PREMIUM_ECONOMY": 2,
            "ECONOMY": 3,
        }

        pending = []

        flights = Flight.objects.prefetch_related("fares").all()

        for flight in flights:
            existing = set(
                FlightSeat.objects.filter(flight=flight)
                .values_list("seat_number", flat=True)
            )

            next_row = 1
            fares = sorted(
                flight.fares.all(),
                key=lambda fare: cabin_order.get(fare.cabin_class, 99),
            )

            for fare in fares:
                capacity = fare.seats_total
                row_count = (capacity + len(columns) - 1) // len(columns)

                if next_row + row_count > 1000:
                    raise CommandError(
                        f"Seat layout exceeds supported row numbers for {flight.flight_number}."
                    )

                for index in range(capacity):
                    row = next_row + index // len(columns)
                    letter = columns[index % len(columns)]
                    seat_number = f"{row}{letter}"

                    if seat_number in existing:
                        continue

                    pending.append(
                        FlightSeat(
                            flight=flight,
                            cabin_class=fare.cabin_class,
                            seat_number=seat_number,
                            row_number=row,
                            seat_letter=letter,
                            seat_type=(
                                FlightSeat.SeatType.EXTRA_LEGROOM
                                if index < len(columns)
                                else FlightSeat.SeatType.STANDARD
                            ),
                            is_active=True,
                        )
                    )
                    existing.add(seat_number)

                next_row += row_count

        FlightSeat.objects.bulk_create(
            pending,
            batch_size=5000,
            ignore_conflicts=True,
        )

        return len(pending)
    def _flights(self, airports, airlines, days):
        today = timezone.now().date()
        seeds = seed_data.generate_flight_seeds(today, days)
        existing = set(Flight.objects.filter(departure_at__gt=timezone.now()).values_list(
            "airline__code", "flight_number", "departure_at"))
        flights, fares, baggage = [], [], []
        for s in seeds:
            if (s.airline_code, s.flight_number, s.departure_at) in existing:
                continue
            flight = Flight(airline=airlines[s.airline_code], flight_number=s.flight_number,
                            origin=airports[s.origin], destination=airports[s.destination],
                            departure_at=s.departure_at, arrival_at=s.arrival_at,
                            aircraft_type=s.aircraft_type, data_source=DataSource.SIMULATED)
            flights.append(flight)
            for f in s.fares:
                fare = Fare(flight=flight, cabin_class=f.cabin_class, currency="USD", base_fare=f.base_fare,
                            taxes=f.taxes, seats_total=f.seats_total, seats_available=f.seats_available,
                            is_refundable=f.is_refundable)
                fares.append(fare)
                b = f.baggage
                baggage.append(BaggagePolicy(
                    fare=fare, cabin_bag_kg=b.cabin_bag_kg, checked_pieces_included=b.checked_pieces_included,
                    checked_kg_per_piece=b.checked_kg_per_piece, extra_kg_price=b.extra_kg_price,
                    extra_piece_price=b.extra_piece_price, extra_price_certainty=b.extra_price_certainty))
        Flight.objects.bulk_create(flights, batch_size=500)
        Fare.objects.bulk_create(fares, batch_size=500)
        BaggagePolicy.objects.bulk_create(baggage, batch_size=500)
        return len(flights)


