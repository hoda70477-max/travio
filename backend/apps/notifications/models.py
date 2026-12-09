from django.conf import settings
from django.db import models

from apps.core.models import UUIDTimeStampedModel


class Notification(UUIDTimeStampedModel):
    class Kind(models.TextChoices):
        BOOKING_CONFIRMED = "BOOKING_CONFIRMED", "Booking confirmed"
        PAYMENT_FAILED = "PAYMENT_FAILED", "Payment failed"
        BOOKING_EXPIRED = "BOOKING_EXPIRED", "Booking expired"
        BOOKING_CANCELLED = "BOOKING_CANCELLED", "Booking cancelled"
        REFUND_UPDATE = "REFUND_UPDATE", "Refund update"
        FLIGHT_CANCELLED = "FLIGHT_CANCELLED", "Flight cancelled by airline"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=24, choices=Kind.choices)
    title = models.CharField(max_length=140)
    body = models.TextField()
    booking = models.ForeignKey("bookings.Booking", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_read", "-created_at"], name="notif_user_unread_idx")]
