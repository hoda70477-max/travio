from django.conf import settings
from django.db import models

from apps.core.models import UUIDTimeStampedModel

from .domain import BookingStatus

STATUS_CHOICES = [(s.value, s.value) for s in BookingStatus]


class Booking(UUIDTimeStampedModel):
    pnr = models.CharField(max_length=6, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=BookingStatus.PENDING_PAYMENT.value)
    currency = models.CharField(max_length=3)
    # Computed by the server from the pricing engine. Never accepted from the client.
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    base_fare_total = models.DecimalField(max_digits=12, decimal_places=2)
    taxes_total = models.DecimalField(max_digits=12, decimal_places=2)
    price_snapshot = models.JSONField()               # immutable itemised quote at booking time
    payment_method = models.CharField(max_length=20)
    contact_email = models.EmailField()
    expires_at = models.DateTimeField(null=True, blank=True)     # payment window for unpaid bookings
    idempotency_key = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(total_amount__gte=0), name="booking_total_non_negative"),
            models.UniqueConstraint(fields=["user", "idempotency_key"], name="booking_unique_idempotency_per_user",
                                    condition=models.Q(idempotency_key__isnull=False)),
        ]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="booking_user_created_idx"),
            models.Index(fields=["status", "expires_at"], name="booking_status_expiry_idx"),
        ]

    def __str__(self):
        return self.pnr


class BookingSegment(UUIDTimeStampedModel):
    """One flight on a booking (the MVP has exactly one; round-trip will add a second)."""

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="segments")
    sequence = models.PositiveSmallIntegerField(default=0)
    flight = models.ForeignKey("catalog.Flight", on_delete=models.PROTECT, related_name="booking_segments")
    fare = models.ForeignKey("catalog.Fare", on_delete=models.PROTECT, related_name="booking_segments")

    class Meta:
        ordering = ["sequence"]
        constraints = [models.UniqueConstraint(fields=["booking", "sequence"], name="segment_unique_sequence")]


class BookingPassenger(UUIDTimeStampedModel):
    """A traveller on a booking. Names are copied so later profile edits never change an issued ticket."""

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="passengers")
    passenger = models.ForeignKey("passengers.Passenger", on_delete=models.PROTECT, related_name="booking_entries")
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    date_of_birth = models.DateField()
    nationality = models.CharField(max_length=2)
    extra_kg = models.PositiveSmallIntegerField(default=0)
    extra_pieces = models.PositiveSmallIntegerField(default=0)
    ticket_number = models.CharField(max_length=14, null=True, blank=True, unique=True)   # issued on confirmation

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["booking", "passenger"], name="bookingpassenger_unique")]


class BookingStatusHistory(UUIDTimeStampedModel):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="history")
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    reason = models.CharField(max_length=255, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="+")

    class Meta:
        ordering = ["created_at"]
