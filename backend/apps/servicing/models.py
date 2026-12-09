from django.conf import settings
from django.db import models

from apps.core.models import UUIDTimeStampedModel


class CancellationRequest(UUIDTimeStampedModel):
    """A cancellation and its full refund calculation. Kept forever as history."""

    class Status(models.TextChoices):
        AWAITING_DECISION = "AWAITING_DECISION", "Awaiting passenger decision"   # airline cancelled the flight
        COMPLETED = "COMPLETED", "Completed"

    booking = models.ForeignKey("bookings.Booking", on_delete=models.PROTECT, related_name="cancellation_requests")
    initiated_by = models.CharField(max_length=10)                 # PASSENGER | AIRLINE | ADMIN
    reason = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices)
    currency = models.CharField(max_length=3)
    base_fare = models.DecimalField(max_digits=12, decimal_places=2)
    airline_penalty = models.DecimalField(max_digits=12, decimal_places=2)
    platform_fee = models.DecimalField(max_digits=12, decimal_places=2)
    unused_taxes = models.DecimalField(max_digits=12, decimal_places=2)
    ancillary_refund = models.DecimalField(max_digits=12, decimal_places=2, default=0)   # fees refunded on airline cancellations
    total_refund = models.DecimalField(max_digits=12, decimal_places=2)
    uncovered_charges = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    hours_before_departure = models.IntegerField()
    is_simulated = models.BooleanField(default=True)
    refund = models.OneToOneField("payments.Refund", null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="cancellation_request")
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.CheckConstraint(condition=models.Q(total_refund__gte=0), name="cancellation_refund_non_negative")]
