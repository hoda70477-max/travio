from django.db import models

from apps.core.models import UUIDTimeStampedModel

from .domain import PaymentStatus, RefundStatus

PAYMENT_STATUS_CHOICES = [(s.value, s.value) for s in PaymentStatus]
REFUND_STATUS_CHOICES = [(s.value, s.value) for s in RefundStatus]


class Payment(UUIDTimeStampedModel):
    """A payment attempt. Never contains card data. A retry after a failure is a NEW attempt."""

    class Method(models.TextChoices):
        CARD = "CARD", "Card (simulated)"

    booking = models.ForeignKey("bookings.Booking", on_delete=models.PROTECT, related_name="payments")
    method = models.CharField(max_length=20, choices=Method.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default=PaymentStatus.INITIATED.value)
    idempotency_key = models.CharField(max_length=64)
    provider = models.CharField(max_length=20, default="SIMULATED")
    provider_reference = models.CharField(max_length=40, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    is_simulated = models.BooleanField(default=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["booking", "idempotency_key"], name="payment_unique_idempotency"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="payment_amount_positive"),
        ]


class Refund(UUIDTimeStampedModel):
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=20, choices=REFUND_STATUS_CHOICES, default=RefundStatus.REQUESTED.value)
    provider_reference = models.CharField(max_length=40, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    is_simulated = models.BooleanField(default=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name="refund_amount_positive")]


class PaymentTransaction(UUIDTimeStampedModel):
    """Append-only ledger of money movements and attempts. Rows are never updated or deleted."""

    class Kind(models.TextChoices):
        CHARGE = "CHARGE", "Charge"
        REFUND = "REFUND", "Refund"

    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="transactions")
    refund = models.ForeignKey(Refund, null=True, blank=True, on_delete=models.PROTECT, related_name="transactions")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    succeeded = models.BooleanField()
    provider_reference = models.CharField(max_length=40, blank=True)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
