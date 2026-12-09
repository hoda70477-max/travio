from zoneinfo import ZoneInfo

from django.utils import timezone
from rest_framework import serializers

from apps.airlines.api.serializers import AirlineBriefSerializer
from apps.bookings.models import Booking, BookingPassenger, BookingStatusHistory
from apps.catalog.api.serializers import AirportSerializer
from apps.payments.models import Payment, Refund
from apps.servicing.models import CancellationRequest

from apps.bookings.services import UNPAID

PAYMENT_METHODS = [("CARD", "Card (simulated)")]


# ----------------------------------------------------------------------------- input
class BookingPassengerInputSerializer(serializers.Serializer):
    passenger_id = serializers.UUIDField()
    extra_kg = serializers.IntegerField(min_value=0, max_value=100, default=0)
    extra_pieces = serializers.IntegerField(min_value=0, max_value=5, default=0)


class BookingCreateSerializer(serializers.Serializer):
    """Note: there is deliberately NO price field. The server computes every amount."""

    fare_id = serializers.UUIDField()
    passengers = BookingPassengerInputSerializer(many=True, allow_empty=False, max_length=9)
    payment_method = serializers.ChoiceField(choices=PAYMENT_METHODS)
    contact_email = serializers.EmailField(required=False)


class QuotePassengerSerializer(serializers.Serializer):
    extra_kg = serializers.IntegerField(min_value=0, max_value=100, default=0)
    extra_pieces = serializers.IntegerField(min_value=0, max_value=5, default=0)


class QuoteRequestSerializer(serializers.Serializer):
    fare_id = serializers.UUIDField()
    passengers = QuotePassengerSerializer(many=True, allow_empty=False, max_length=9)
    payment_method = serializers.ChoiceField(choices=PAYMENT_METHODS, required=False)


class PaySerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=PAYMENT_METHODS)
    simulate = serializers.ChoiceField(choices=["SUCCESS", "DECLINED", "ERROR"], default="SUCCESS",
                                       help_text="Demo switch for the SIMULATED gateway (ignored when simulation controls are off).")


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    expected_total_refund = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0,
                                                     help_text="The refund amount the passenger was shown. Must match the server's current estimate.")


# ----------------------------------------------------------------------------- output
def _flight_summary(flight):
    return {
        "id": str(flight.id), "flight_number": flight.flight_number,
        "airline": AirlineBriefSerializer(flight.airline).data,
        "origin": AirportSerializer(flight.origin).data, "destination": AirportSerializer(flight.destination).data,
        "departure_at": flight.departure_at, "arrival_at": flight.arrival_at,
        "departure_local": flight.departure_at.astimezone(ZoneInfo(flight.origin.timezone)).isoformat(),
        "arrival_local": flight.arrival_at.astimezone(ZoneInfo(flight.destination.timezone)).isoformat(),
        "status": flight.status, "data_source": flight.data_source,
    }


class BookingPassengerSerializer(serializers.ModelSerializer):
    class Meta:
        model = BookingPassenger
        fields = ("id", "first_name", "last_name", "date_of_birth", "nationality", "extra_kg", "extra_pieces",
                  "ticket_number")


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ("id", "method", "amount", "currency", "status", "failure_reason", "provider_reference",
                  "is_simulated", "created_at")


class RefundSerializer(serializers.ModelSerializer):
    class Meta:
        model = Refund
        fields = ("id", "amount", "currency", "status", "failure_reason", "is_simulated", "created_at")


class CancellationRequestSerializer(serializers.ModelSerializer):
    refund = RefundSerializer(read_only=True)

    class Meta:
        model = CancellationRequest
        fields = ("id", "initiated_by", "reason", "status", "currency", "base_fare", "airline_penalty", "platform_fee",
                  "unused_taxes", "ancillary_refund", "total_refund", "uncovered_charges", "hours_before_departure",
                  "is_simulated", "refund", "created_at", "completed_at")


class HistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = BookingStatusHistory
        fields = ("from_status", "to_status", "reason", "created_at")


class BookingListSerializer(serializers.ModelSerializer):
    flight = serializers.SerializerMethodField()
    cabin_class = serializers.SerializerMethodField()
    passenger_count = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = ("id", "pnr", "status", "total_amount", "currency", "created_at", "expires_at", "flight",
                  "cabin_class", "passenger_count")

    def _segment(self, booking):
        return booking.segments.all()[0]

    def get_flight(self, booking) -> dict:
        return _flight_summary(self._segment(booking).flight)

    def get_cabin_class(self, booking) -> str:
        return self._segment(booking).fare.cabin_class

    def get_passenger_count(self, booking) -> int:
        return len(booking.passengers.all())


class BookingDetailSerializer(BookingListSerializer):
    passengers = BookingPassengerSerializer(many=True, read_only=True)
    price = serializers.JSONField(source="price_snapshot", read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    cancellation_requests = CancellationRequestSerializer(many=True, read_only=True)
    history = HistorySerializer(many=True, read_only=True)
    baggage_allowance = serializers.SerializerMethodField()
    can_pay = serializers.SerializerMethodField()
    can_cancel = serializers.SerializerMethodField()
    is_simulated = serializers.SerializerMethodField()

    class Meta(BookingListSerializer.Meta):
        fields = BookingListSerializer.Meta.fields + (
            "contact_email", "payment_method", "passengers", "price", "payments", "cancellation_requests", "history",
            "baggage_allowance", "can_pay", "can_cancel", "is_simulated")

    def get_baggage_allowance(self, booking) -> dict:
        bag = self._segment(booking).fare.baggage
        return {"cabin_bag_kg": bag.cabin_bag_kg, "checked_pieces_included": bag.checked_pieces_included,
                "checked_kg_per_piece": bag.checked_kg_per_piece}

    def get_can_pay(self, booking) -> bool:
        return booking.status in UNPAID and (booking.expires_at is None or booking.expires_at > timezone.now())

    def get_can_cancel(self, booking) -> bool:
        if booking.status in UNPAID or booking.status == "DISRUPTED":
            return True
        return booking.status == "CONFIRMED" and self._segment(booking).flight.departure_at > timezone.now()

    def get_is_simulated(self, booking) -> bool:
        return True


class AirlineBookingSerializer(serializers.ModelSerializer):
    """What airline staff see: enough to operate the flight, no dates of birth or contact details."""

    flight = serializers.SerializerMethodField()
    cabin_class = serializers.SerializerMethodField()
    passengers = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = ("id", "pnr", "status", "created_at", "flight", "cabin_class", "passengers")

    def get_flight(self, booking) -> dict:
        return _flight_summary(booking.segments.all()[0].flight)

    def get_cabin_class(self, booking) -> str:
        return booking.segments.all()[0].fare.cabin_class

    def get_passengers(self, booking) -> list:
        return [{"first_name": p.first_name, "last_name": p.last_name, "ticket_number": p.ticket_number,
                 "extra_kg": p.extra_kg, "extra_pieces": p.extra_pieces} for p in booking.passengers.all()]


class AdminBookingSerializer(BookingDetailSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)

    class Meta(BookingDetailSerializer.Meta):
        fields = BookingDetailSerializer.Meta.fields + ("user_email",)
