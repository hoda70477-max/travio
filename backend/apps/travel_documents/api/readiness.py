from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from django.shortcuts import get_object_or_404
from django.utils import timezone

from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.bookings.models import Booking, BookingPassenger
from apps.core.permissions import IsPassenger
from apps.travel_documents.domain import (
    DocumentType,
    FindingStatus,
    HeldDocument,
    VerificationStatus,
    evaluate_documents,
)
from apps.travel_documents.models import TravelDocument
from apps.travel_documents.requirements import demo_requirements_for_trip


class ReadinessCheckSerializer(serializers.Serializer):
    booking_id = serializers.UUIDField()
    booking_passenger_id = serializers.UUIDField()


class ReadinessCheckView(APIView):
    permission_classes = [IsAuthenticated, IsPassenger]

    @extend_schema(
        request=ReadinessCheckSerializer,
        responses=OpenApiTypes.OBJECT,
    )
    def post(self, request):
        serializer = ReadinessCheckSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        booking_id = serializer.validated_data["booking_id"]
        booking_passenger_id = serializer.validated_data["booking_passenger_id"]

        # A booking belonging to another account is indistinguishable from a missing one.
        booking = get_object_or_404(
            Booking.objects.filter(user=request.user).prefetch_related("segments"),
            pk=booking_id,
        )

        booking_passenger = get_object_or_404(
            BookingPassenger.objects.select_related("passenger").filter(
                booking=booking,
                passenger__owner=request.user,
            ),
            pk=booking_passenger_id,
        )

        segment = (
            booking.segments
            .select_related("flight__origin", "flight__destination")
            .first()
        )

        if segment is None:
            raise ValidationError({"booking_id": ["This booking has no flight segment."]})

        flight = segment.flight
        origin_code = flight.origin.country_code
        destination_code = flight.destination.country_code

        if origin_code == destination_code:
            raise ValidationError({
                "booking_id": [
                    "The demo readiness checker currently supports international flights only."
                ]
            })

        requirements = demo_requirements_for_trip(
            origin_country_code=origin_code,
            destination_country_code=destination_code,
        )

        documents = TravelDocument.objects.filter(
            passenger=booking_passenger.passenger
        )

        held_documents = [
            HeldDocument(
                document_type=DocumentType(document.document_type),
                expiry_date=document.expiry_date,
                verification_status=VerificationStatus(document.verification_status),
            )
            for document in documents
        ]

        departure_date = flight.departure_at.astimezone(
            __import__("zoneinfo").ZoneInfo(flight.origin.timezone)
        ).date()

        result = evaluate_documents(
            requirements,
            held_documents,
            last_travel_date=departure_date,
            today=timezone.localdate(),
        )

        statuses = {finding.status for finding in result.findings}

        if statuses.intersection({
            FindingStatus.MISSING,
            FindingStatus.EXPIRED,
            FindingStatus.EXPIRES_TOO_SOON,
            FindingStatus.REJECTED,
        }):
            outcome = "ACTION_REQUIRED"
        elif FindingStatus.PENDING_VERIFICATION in statuses:
            outcome = "PENDING_REVIEW"
        else:
            outcome = "NO_DEMO_ISSUES_FOUND"

        findings = [
            {
                "document_type": finding.requirement.document_type.value,
                "status": finding.status.value,
                "message": finding.message,
                "document_expiry": (
                    finding.document_expiry.isoformat()
                    if finding.document_expiry else None
                ),
                "required_until": (
                    finding.required_valid_until.isoformat()
                    if finding.required_valid_until else None
                ),
            }
            for finding in result.findings
        ]

        return Response({
            "booking_id": str(booking.id),
            "pnr": booking.pnr,
            "passenger": {
                "booking_passenger_id": str(booking_passenger.id),
                "first_name": booking_passenger.first_name,
                "last_name": booking_passenger.last_name,
                "nationality": booking_passenger.nationality,
            },
            "flight": {
                "flight_number": flight.flight_number,
                "origin": flight.origin.iata_code,
                "origin_country": origin_code,
                "destination": flight.destination.iata_code,
                "destination_country": destination_code,
                "departure_date": departure_date.isoformat(),
            },
            "outcome": outcome,
            "findings": findings,
            "dataset_label": result.dataset_label,
            "disclaimer": result.disclaimer,
            "scope_note": (
                "This demo checks passport expiry only. It does not check visa rules, "
                "transit rules, or permission to enter a country."
            ),
            "is_simulated": True,
        })

