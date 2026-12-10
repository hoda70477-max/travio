from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

from apps.airlines.models import Airline
from apps.core.models import UUIDTimeStampedModel
from apps.pricing.domain import BaggagePolicy as DomainBaggagePolicy
from apps.pricing.domain import Certainty

from .validators import validate_timezone


class Airport(UUIDTimeStampedModel):
    iata_code = models.CharField(
        max_length=3, unique=True,
        validators=[RegexValidator(r"^[A-Z]{3}$", "Use a 3-letter uppercase IATA code, e.g. CAI.")],
    )
    name = models.CharField(max_length=150)
    city = models.CharField(max_length=100)
    country_code = models.CharField(max_length=2, validators=[RegexValidator(r"^[A-Z]{2}$", "2-letter ISO code.")])
    timezone = models.CharField(max_length=64, validators=[validate_timezone])

    class Meta:
        ordering = ["iata_code"]

    def __str__(self):
        return f"{self.iata_code} - {self.city}"


class FlightStatus(models.TextChoices):
    SCHEDULED = "SCHEDULED", "Scheduled"
    CANCELLED = "CANCELLED", "Cancelled"
    COMPLETED = "COMPLETED", "Completed"


class DataSource(models.TextChoices):
    SIMULATED = "SIMULATED", "Simulated"
    LIVE = "LIVE", "Live"          # reserved for a future real provider adapter


class CabinClass(models.TextChoices):
    ECONOMY = "ECONOMY", "Economy"
    PREMIUM_ECONOMY = "PREMIUM_ECONOMY", "Premium economy"
    BUSINESS = "BUSINESS", "Business"
    FIRST = "FIRST", "First"


class Flight(UUIDTimeStampedModel):
    """One operated flight segment (direct flights only in the MVP)."""

    airline = models.ForeignKey(Airline, on_delete=models.PROTECT, related_name="flights")
    flight_number = models.CharField(max_length=8)        # includes the airline code, e.g. X1101
    origin = models.ForeignKey(Airport, on_delete=models.PROTECT, related_name="departures")
    destination = models.ForeignKey(Airport, on_delete=models.PROTECT, related_name="arrivals")
    departure_at = models.DateTimeField()                 # stored in UTC
    arrival_at = models.DateTimeField()
    aircraft_type = models.CharField(max_length=40, blank=True)
    status = models.CharField(max_length=12, choices=FlightStatus.choices, default=FlightStatus.SCHEDULED)
    cancellation_reason = models.CharField(max_length=255, blank=True)
    data_source = models.CharField(max_length=10, choices=DataSource.choices, default=DataSource.SIMULATED)

    class Meta:
        ordering = ["departure_at"]
        constraints = [
            models.CheckConstraint(condition=~models.Q(origin=models.F("destination")),
                                   name="flight_origin_differs_from_destination"),
            models.CheckConstraint(condition=models.Q(arrival_at__gt=models.F("departure_at")),
                                   name="flight_arrives_after_departure"),
            models.UniqueConstraint(fields=["airline", "flight_number", "departure_at"],
                                    name="flight_unique_per_airline_number_departure"),
        ]
        indexes = [
            models.Index(fields=["origin", "destination", "departure_at"], name="flight_route_time_idx"),
            models.Index(fields=["departure_at"], name="flight_departure_idx"),
        ]

    def __str__(self):
        return f"{self.flight_number} {self.origin_id} -> {self.destination_id}"

    @property
    def duration_minutes(self):
        return int((self.arrival_at - self.departure_at).total_seconds() // 60)


class Fare(UUIDTimeStampedModel):
    """Price and inventory for one cabin on one flight."""

    flight = models.ForeignKey(Flight, on_delete=models.CASCADE, related_name="fares")
    cabin_class = models.CharField(max_length=16, choices=CabinClass.choices)
    currency = models.CharField(max_length=3, default="USD",
                                validators=[RegexValidator(r"^[A-Z]{3}$", "3-letter uppercase currency code.")])
    base_fare = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    taxes = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    seats_total = models.PositiveIntegerField()
    seats_available = models.PositiveIntegerField()
    is_refundable = models.BooleanField(default=False)

    class Meta:
        ordering = ["flight", "cabin_class"]
        constraints = [
            models.UniqueConstraint(fields=["flight", "cabin_class"], name="fare_unique_cabin_per_flight"),
            models.CheckConstraint(condition=models.Q(seats_available__lte=models.F("seats_total")),
                                   name="fare_seats_available_lte_total"),
            models.CheckConstraint(condition=models.Q(base_fare__gte=0) & models.Q(taxes__gte=0),
                                   name="fare_amounts_non_negative"),
        ]

    def __str__(self):
        return f"{self.flight} {self.cabin_class}"


class BaggagePolicy(UUIDTimeStampedModel):
    """Baggage allowance and extra-baggage prices for a fare. A null price means 'not available'."""

    class PriceCertainty(models.TextChoices):
        CONFIRMED = "CONFIRMED", "Confirmed"
        ESTIMATED = "ESTIMATED", "Estimated"

    fare = models.OneToOneField(Fare, on_delete=models.CASCADE, related_name="baggage")
    cabin_bag_kg = models.PositiveSmallIntegerField(default=7)
    checked_pieces_included = models.PositiveSmallIntegerField(default=1)
    checked_kg_per_piece = models.PositiveSmallIntegerField(default=23)
    extra_kg_price = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True,
                                         validators=[MinValueValidator(0)])
    extra_piece_price = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True,
                                            validators=[MinValueValidator(0)])
    extra_price_certainty = models.CharField(max_length=10, choices=PriceCertainty.choices,
                                             default=PriceCertainty.CONFIRMED)

    def to_domain(self):
        """Convert to the framework-free pricing-engine value object."""
        return DomainBaggagePolicy(
            cabin_bag_kg=self.cabin_bag_kg,
            checked_pieces_included=self.checked_pieces_included,
            checked_kg_per_piece=self.checked_kg_per_piece,
            extra_kg_price=self.extra_kg_price,
            extra_piece_price=self.extra_piece_price,
            extra_price_certainty=Certainty(self.extra_price_certainty),
        )

class FlightSeat(UUIDTimeStampedModel):
    """A physical seat on one flight."""

    class SeatType(models.TextChoices):
        STANDARD = "STANDARD", "Standard"
        EXTRA_LEGROOM = "EXTRA_LEGROOM", "Extra legroom"
        EXIT_ROW = "EXIT_ROW", "Exit row"

    flight = models.ForeignKey(
        Flight,
        on_delete=models.CASCADE,
        related_name="seats",
    )
    cabin_class = models.CharField(
        max_length=16,
        choices=CabinClass.choices,
    )
    seat_number = models.CharField(
        max_length=4,
        validators=[
            RegexValidator(
                r"^[1-9][0-9]{0,2}[A-F]$",
                "Use a seat label such as 12A.",
            )
        ],
    )
    row_number = models.PositiveSmallIntegerField()
    seat_letter = models.CharField(
        max_length=1,
        validators=[RegexValidator(r"^[A-F]$")],
    )
    seat_type = models.CharField(
        max_length=16,
        choices=SeatType.choices,
        default=SeatType.STANDARD,
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["row_number", "seat_letter"]
        constraints = [
            models.UniqueConstraint(
                fields=["flight", "seat_number"],
                name="flight_seat_number_unique",
            ),
            models.UniqueConstraint(
                fields=["flight", "row_number", "seat_letter"],
                name="flight_seat_position_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(row_number__gte=1),
                name="flight_seat_row_positive",
            ),
        ]
        indexes = [
            models.Index(
                fields=["flight", "cabin_class"],
                name="flight_seat_cabin_idx",
            ),
        ]

    def __str__(self):
        return f"{self.flight.flight_number} - {self.seat_number}"
