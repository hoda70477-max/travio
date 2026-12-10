from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.bookings.api.serializers import PaymentSerializer, RefundSerializer
from apps.core.permissions import IsPassenger
from apps.payments.models import Payment, PaymentTransaction, Refund
from rest_framework import serializers


class TransactionSerializer(serializers.ModelSerializer):
    payment_id = serializers.UUIDField(read_only=True)
    refund_id = serializers.UUIDField(read_only=True)
    booking_pnr = serializers.CharField(source="payment.booking.pnr", read_only=True)

    class Meta:
        model = PaymentTransaction
        fields = ("id", "kind", "amount", "succeeded", "provider_reference", "note", "payment_id", "refund_id",
                  "booking_pnr", "created_at")


class MyTransactionsView(generics.ListAPIView):
    """Payment transaction history (charges and refunds, including failed attempts)."""

    permission_classes = [IsAuthenticated, IsPassenger]
    serializer_class = TransactionSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return PaymentTransaction.objects.none()
        return PaymentTransaction.objects.filter(payment__booking__user=self.request.user).select_related("payment__booking")


class MyRefundsView(generics.ListAPIView):
    """Refund status for the signed-in passenger."""

    permission_classes = [IsAuthenticated, IsPassenger]
    serializer_class = RefundSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Refund.objects.none()
        return Refund.objects.filter(payment__booking__user=self.request.user)


class ReceiptView(APIView):
    """Receipt for a successful (simulated) payment."""

    permission_classes = [IsAuthenticated, IsPassenger]

    @extend_schema(
        responses={
            200: inline_serializer(
                name="PaymentReceiptResponse",
                fields={
                    "receipt_number": serializers.CharField(),
                    "pnr": serializers.CharField(),
                    "paid_at": serializers.DateTimeField(),
                    "method": serializers.CharField(),
                    "amount": serializers.CharField(),
                    "currency": serializers.CharField(),
                    "lines": serializers.JSONField(),
                    "payment": PaymentSerializer(),
                    "refunds": RefundSerializer(many=True),
                    "is_simulated": serializers.BooleanField(),
                    "notice": serializers.CharField(),
                },
            ),
        }
    )
    def get(self, request, pk):
        payment = (Payment.objects.select_related("booking").filter(pk=pk, booking__user=request.user).first())
        if payment is None:
            raise NotFound("Payment not found.")
        if payment.status not in ("SUCCEEDED", "PARTIALLY_REFUNDED", "REFUNDED"):
            raise ValidationError({"detail": ["A receipt is only available for successful payments."]})
        booking = payment.booking
        return Response({
            "receipt_number": f"RCPT-{booking.pnr}-{str(payment.id)[:8].upper()}",
            "pnr": booking.pnr, "paid_at": payment.created_at, "method": payment.method,
            "amount": str(payment.amount), "currency": payment.currency, "lines": booking.price_snapshot["lines"],
            "payment": PaymentSerializer(payment).data, "refunds": RefundSerializer(payment.refunds.all(), many=True).data,
            "is_simulated": True,
            "notice": "SIMULATED receipt. No real payment was made and this is not a tax invoice.",
        })
