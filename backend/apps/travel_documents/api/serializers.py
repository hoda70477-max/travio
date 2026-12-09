from datetime import date

from rest_framework import serializers

from apps.passengers.models import Passenger
from apps.travel_documents.models import TravelDocument


class TravelDocumentSerializer(serializers.ModelSerializer):
    passenger = serializers.PrimaryKeyRelatedField(
        queryset=Passenger.objects.none()
    )

    class Meta:
        model = TravelDocument
        fields = [
            "id",
            "passenger",
            "document_type",
            "issuing_country",
            "expiry_date",
            "verification_status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "verification_status",
            "created_at",
            "updated_at",
        ]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")

        if request and request.user.is_authenticated:
            fields["passenger"].queryset = Passenger.objects.filter(
                owner=request.user
            )

        return fields

    def validate_issuing_country(self, value):
        value = value.upper()

        if len(value) != 2 or not value.isalpha() or not value.isascii():
            raise serializers.ValidationError(
                "Use a valid 2-letter country code, e.g. EG."
            )

        return value

    def validate_expiry_date(self, value):
        if value < date.today():
            raise serializers.ValidationError(
                "Expiry date cannot be in the past."
            )

        return value
