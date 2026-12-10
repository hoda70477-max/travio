"""Simulated payments and refunds. No real money moves and no card data is ever accepted or stored."""
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.audit.services import record as audit
from apps.bookings import services as booking_services
from apps.bookings.domain import BookingStatus
from apps.bookings.models import Booking
from apps.common.money import ZERO
from apps.core.exceptions import Conflict
from apps.notifications.models import Notification
from apps.notifications.services import notify
from integrations.payments import get_gateway

from .domain import PAYMENT_STATE_MACHINE, REFUND_STATE_MACHINE, PaymentStatus, RefundStatus
from .models import Payment, PaymentTransaction, Refund

B, P, R = BookingStatus, PaymentStatus, RefundStatus


def _set_payment_status(payment, target):
    PAYMENT_STATE_MACHINE.ensure(P(payment.status), target)
    payment.status = target.value
    payment.save(update_fields=["status", "updated_at"])


@transaction.atomic
def _pay_booking(*, user, booking_id, method, idempotency_key, simulate="SUCCESS"):
    """Pay for a booking (simulated). Replaying the same ``idempotency_key`` never charges twice."""
    try:
        booking = Booking.objects.select_for_update().get(pk=booking_id, user=user)
    except Booking.DoesNotExist as exc:
        raise NotFound("Booking not found.") from exc
    existing = Payment.objects.filter(booking=booking, idempotency_key=idempotency_key).first()
    if existing:
        return existing, False
    if method != booking.payment_method:
        raise ValidationError({"method": [f"This booking was priced for payment by {booking.payment_method}."]})
    if booking.status not in booking_services.UNPAID:
        raise Conflict(f"A booking with status {booking.status} cannot be paid.")
    if booking.expires_at is not None and booking.expires_at < timezone.now():
        booking_services.record_status(booking, B.EXPIRED, reason="Payment window expired")
        booking_services.release_seats(booking)
        return None, False
    if booking.status == B.PAYMENT_FAILED.value:
        booking_services.record_status(booking, B.PENDING_PAYMENT, reason="Payment retried", actor=user)

    if not getattr(settings, "TRAVIO_SIMULATION_CONTROLS", False):
        simulate = "SUCCESS"                       # outcome switches are a demo/testing tool only
    payment = Payment.objects.create(booking=booking, method=method, amount=booking.total_amount,
                                     currency=booking.currency, idempotency_key=idempotency_key)
    result = get_gateway().charge(amount=booking.total_amount, currency=booking.currency,
                                  reference=f"booking-{booking.pnr}", simulate=simulate)
    payment.provider_reference = result.reference
    PaymentTransaction.objects.create(payment=payment, kind=PaymentTransaction.Kind.CHARGE, amount=payment.amount,
                                      succeeded=result.success, provider_reference=result.reference,
                                      note=result.failure_reason)
    if result.success:
        payment.save(update_fields=["provider_reference", "updated_at"])
        _set_payment_status(payment, P.SUCCEEDED)
        booking_services.confirm_booking(booking, actor=user)
        audit(user, "PAYMENT_SUCCEEDED", payment, pnr=booking.pnr, amount=str(payment.amount), simulated=True)
    else:
        payment.failure_reason = result.failure_reason
        payment.save(update_fields=["provider_reference", "failure_reason", "updated_at"])
        _set_payment_status(payment, P.FAILED)
        booking_services.record_status(booking, B.PAYMENT_FAILED, reason=result.failure_reason, actor=user)
        notify(user, Notification.Kind.PAYMENT_FAILED, f"Payment for {booking.pnr} failed",
               f"{result.failure_reason} Your seats are held until the payment window ends; you can try again.", booking)
        audit(user, "PAYMENT_FAILED", payment, pnr=booking.pnr, reason=result.failure_reason, simulated=True)
    return payment, True


def pay_booking(*, user, booking_id, method, idempotency_key, simulate="SUCCESS"):
    """Commit expiry changes before reporting that payment is no longer allowed."""
    payment, created = _pay_booking(
        user=user,
        booking_id=booking_id,
        method=method,
        idempotency_key=idempotency_key,
        simulate=simulate,
    )
    if payment is None:
        raise Conflict("The payment window has expired. Please search and book again.")
    return payment, created


@transaction.atomic
def issue_refund(*, booking, amount, simulate="SUCCESS", payment_id=None):
    """Refund an amount against a specific eligible payment, or the latest eligible payment."""
    payments = Payment.objects.select_for_update().filter(
        booking=booking,
        status__in=[P.SUCCEEDED.value, P.PARTIALLY_REFUNDED.value],
    )
    if payment_id is not None:
        payments = payments.filter(pk=payment_id)

    payment = payments.order_by("-created_at").first()
    if payment is None:
        raise Conflict("There is no successful payment to refund.")
    already = sum((r.amount for r in payment.refunds.exclude(status=R.FAILED.value)), ZERO)
    if amount <= ZERO or already + amount > payment.amount:
        raise Conflict("The refund amount exceeds what was paid.")

    refund = Refund.objects.create(payment=payment, amount=amount, currency=payment.currency)
    if not getattr(settings, "TRAVIO_SIMULATION_CONTROLS", False):
        simulate = "SUCCESS"
    REFUND_STATE_MACHINE.ensure(R(refund.status), R.PROCESSING)
    refund.status = R.PROCESSING.value
    refund.save(update_fields=["status", "updated_at"])
    result = get_gateway().refund(amount=amount, currency=payment.currency,
                                  original_reference=payment.provider_reference,
                                  reference=f"refund-{booking.pnr}", simulate=simulate)
    refund.provider_reference = result.reference
    PaymentTransaction.objects.create(payment=payment, refund=refund, kind=PaymentTransaction.Kind.REFUND,
                                      amount=amount, succeeded=result.success, provider_reference=result.reference,
                                      note=result.failure_reason)
    if result.success:
        REFUND_STATE_MACHINE.ensure(R.PROCESSING, R.COMPLETED)
        refund.status = R.COMPLETED.value
        refund.save(update_fields=["status", "provider_reference", "updated_at"])
        target = P.REFUNDED if already + amount == payment.amount else P.PARTIALLY_REFUNDED
        if P(payment.status) is not target:             # PARTIALLY_REFUNDED -> PARTIALLY_REFUNDED is not a transition
            _set_payment_status(payment, target)
        notify(booking.user, Notification.Kind.REFUND_UPDATE, f"Refund for {booking.pnr} completed",
               f"{amount} {payment.currency} was refunded (simulated).", booking)
    else:
        REFUND_STATE_MACHINE.ensure(R.PROCESSING, R.FAILED)
        refund.status = R.FAILED.value
        refund.failure_reason = result.failure_reason
        refund.save(update_fields=["status", "provider_reference", "failure_reason", "updated_at"])
        notify(booking.user, Notification.Kind.REFUND_UPDATE, f"Refund for {booking.pnr} failed",
               "The refund could not be processed. Support will retry it.", booking)
    audit(booking.user, f"REFUND_{refund.status}", refund, pnr=booking.pnr, amount=str(amount), simulated=True)
    return refund
