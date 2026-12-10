from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.bookings import services, change_services
from apps.bookings.models import Booking
from apps.catalog.models import Fare
from apps.catalog.pricing_preview import quote_to_dict
from apps.core.permissions import IsAdminRole, IsAirlineStaff, IsPassenger
from apps.payments import services as payment_services
from apps.pricing.domain import PassengerSelection, build_quote
from apps.pricing.rules import payment_fee_rule, service_fee_rule
from apps.servicing import services as servicing_services

from .serializers import (FlightChangeQuoteRequestSerializer, FlightChangeConfirmSerializer, AdminBookingSerializer, AirlineBookingSerializer, BookingCreateSerializer,
                          BookingDetailSerializer, BookingListSerializer, CancelSerializer, PaymentSerializer,
                          PaySerializer, QuoteRequestSerializer, SeatSelectionSerializer)


def _booking_queryset():
    return (Booking.objects.select_related("user")
            .prefetch_related("segments__flight__airline", "segments__flight__origin", "segments__flight__destination",
                              "segments__fare__baggage", "passengers", "payments", "history",
                              "cancellation_requests__refund"))


def _idempotency_key(request, required=False):
    key = request.headers.get("Idempotency-Key", "").strip()
    if required and not key:
        raise ValidationError({"Idempotency-Key": ["Send an Idempotency-Key header (any unique string, max 64 characters)."]})
    if len(key) > 64:
        raise ValidationError({"Idempotency-Key": ["At most 64 characters."]})
    return key or None


class QuoteView(APIView):
    """Transparent total price BEFORE booking. Public, simulated, and computed only on the server."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(request=QuoteRequestSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        serializer = QuoteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            fare = Fare.objects.select_related("flight__airline", "baggage").get(pk=data["fare_id"])
        except Fare.DoesNotExist as exc:
            raise NotFound("Fare not found.") from exc
        quote = build_quote(
            currency=fare.currency, base_fare_per_passenger=fare.base_fare, taxes_per_passenger=fare.taxes,
            baggage_policy=fare.baggage.to_domain(),
            selections=[PassengerSelection(extra_kg=p["extra_kg"], extra_pieces=p["extra_pieces"]) for p in data["passengers"]],
            service_fee_rule=service_fee_rule(), payment_fee_rule=payment_fee_rule(data.get("payment_method")),
        )
        body = quote_to_dict(quote)
        body["fare_id"] = str(fare.id)
        body["cabin_class"] = fare.cabin_class
        body["payment_fee_included"] = data.get("payment_method") is not None
        if data.get("payment_method") is None:
            body["note"] += " The payment fee depends on the payment method and is added once you choose one."
        return Response(body)


class BookingViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The signed-in passenger's own bookings. Other people's bookings are indistinguishable from non-existent (404)."""

    permission_classes = [IsAuthenticated, IsPassenger]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        queryset = _booking_queryset().filter(user=self.request.user)
        wanted = self.request.query_params.get("status")
        return queryset.filter(status=wanted) if wanted else queryset

    def get_serializer_class(self):
        return BookingListSerializer if self.action == "list" else BookingDetailSerializer

    def _detail(self, booking, status_code=status.HTTP_200_OK):
        booking = _booking_queryset().get(pk=booking.pk)
        return Response(BookingDetailSerializer(booking).data, status=status_code)

    @extend_schema(request=BookingCreateSerializer, responses={201: BookingDetailSerializer, 200: BookingDetailSerializer})
    def create(self, request):
        serializer = BookingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        booking, created = services.create_booking(
            user=request.user, fare_id=data["fare_id"], items=data["passengers"],
            payment_method=data["payment_method"], contact_email=data.get("contact_email") or request.user.email,
            idempotency_key=_idempotency_key(request),
        )
        return self._detail(booking, status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @extend_schema(
        request=FlightChangeQuoteRequestSerializer,
        responses=OpenApiTypes.OBJECT,
    )
    @action(detail=True, methods=["post"], url_path="change-quote")
    def change_quote(self, request, pk=None):
        """Create a server-priced flight change quote."""
        booking = self.get_object()
        serializer = FlightChangeQuoteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        change = change_services.create_change_quote(
            user=request.user,
            booking_id=booking.pk,
            fare_id=serializer.validated_data["fare_id"],
            idempotency_key=_idempotency_key(request, required=True),
        )
        return Response(change_services._change_dict(change))

    @extend_schema(
        request=FlightChangeConfirmSerializer,
        responses=OpenApiTypes.OBJECT,
    )
    @action(detail=True, methods=["post"], url_path="change-confirm")
    def change_confirm(self, request, pk=None):
        """Confirm a quoted flight change and settle the simulated price difference."""
        booking = self.get_object()
        serializer = FlightChangeConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        change = change_services.confirm_change(
            user=request.user,
            booking_id=booking.pk,
            change_id=serializer.validated_data["change_id"],
        )
        booking.refresh_from_db()
        return Response({
            "change": change_services._change_dict(change),
            "booking": BookingDetailSerializer(
                _booking_queryset().get(pk=booking.pk)
            ).data,
        })

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["get"], url_path="available-seats")
    def available_seats(self, request, pk=None):
        """List seats for this booking's flight and cabin."""
        booking = self.get_object()
        segment = (
            booking.segments
            .select_related("flight", "fare")
            .order_by("sequence")
            .first()
        )
        if segment is None:
            raise ValidationError({"detail": ["This booking has no flight segment."]})

        seats = services.get_available_seats(booking)

        return Response({
            "flight_id": str(segment.flight_id),
            "flight_number": segment.flight.flight_number,
            "cabin_class": segment.fare.cabin_class,
            "seats": seats,
        })

    @extend_schema(
        request=SeatSelectionSerializer,
        responses={200: BookingDetailSerializer},
    )
    @action(detail=True, methods=["post"], url_path="select-seats")
    def select_seats(self, request, pk=None):
        """Select one seat for each passenger before payment."""
        booking = self.get_object()
        serializer = SeatSelectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        services.select_booking_seats(
            booking=booking,
            assignments=serializer.validated_data["assignments"],
        )
        return self._detail(booking)
    @extend_schema(request=PaySerializer, responses={200: PaymentSerializer, 201: PaymentSerializer})
    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        """Pay with the SIMULATED gateway. Requires an Idempotency-Key header; replays never double-charge."""
        booking = self.get_object()
        serializer = PaySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payment, created = payment_services.pay_booking(
            user=request.user, booking_id=booking.pk, method=serializer.validated_data["method"],
            idempotency_key=_idempotency_key(request, required=True), simulate=serializer.validated_data["simulate"])
        return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["get"])
    def ticket(self, request, pk=None):
        """Electronic ticket (simulated). Only available once the booking is confirmed."""
        booking = self.get_object()
        if booking.status not in ("CONFIRMED", "COMPLETED"):
            raise ValidationError({"detail": ["An e-ticket is only available for confirmed bookings."]})
        data = BookingDetailSerializer(booking).data
        return Response({
            "pnr": data["pnr"], "status": data["status"], "flight": data["flight"], "cabin_class": data["cabin_class"],
            "passengers": [{"name": f"{p['first_name']} {p['last_name']}", "ticket_number": p["ticket_number"],
                            "extra_kg": p["extra_kg"], "extra_pieces": p["extra_pieces"]} for p in data["passengers"]],
            "baggage_allowance": data["baggage_allowance"],
            "total_paid": data["total_amount"], "currency": data["currency"],
            "is_simulated": True,
            "notice": "SIMULATED e-ticket for the TRAVIO demo. It is not valid for real travel.",
        })

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["get"], url_path="cancellation-estimate")
    def cancellation_estimate(self, request, pk=None):
        """The refund calculation, shown BEFORE the passenger confirms a cancellation."""
        booking = self.get_object()
        info = servicing_services.estimate_for_booking(booking)
        if info is None:
            return Response({"total_refund": "0.00", "currency": booking.currency, "is_simulated": True,
                             "explanation": ["This booking is unpaid, so nothing was charged and nothing will be refunded."]})
        return Response({**servicing_services.estimate_to_dict(info), "currency": booking.currency})

    @extend_schema(request=CancelSerializer, responses={200: BookingDetailSerializer})
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        booking = self.get_object()
        serializer = CancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        servicing_services.cancel_booking(user=request.user, booking_id=booking.pk,
                                          reason=serializer.validated_data["reason"],
                                          expected_total_refund=serializer.validated_data["expected_total_refund"])
        return self._detail(booking)


class AirlineBookingViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Airline staff: read-only view of bookings on THEIR airline's flights."""

    permission_classes = [IsAuthenticated, IsAirlineStaff]
    serializer_class = AirlineBookingSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        airline = self.request.user.airline_membership.airline
        queryset = (_booking_queryset().filter(segments__flight__airline=airline).exclude(status__in=["PENDING_PAYMENT", "EXPIRED"])
                    .distinct())
        flight = self.request.query_params.get("flight")
        return queryset.filter(segments__flight_id=flight) if flight else queryset


class AdminBookingViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Administrator: monitor every booking. ``?status=``, ``?pnr=``."""

    permission_classes = [IsAuthenticated, IsAdminRole]
    serializer_class = AdminBookingSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        queryset = _booking_queryset()
        for field in ("status", "pnr"):
            value = self.request.query_params.get(field)
            if value:
                queryset = queryset.filter(**{field: value.upper() if field == "pnr" else value})
        return queryset

