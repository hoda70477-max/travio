import re
from zoneinfo import ZoneInfo

from django.core.validators import RegexValidator
from rest_framework import serializers

from apps.airlines.api.serializers import AirlineBriefSerializer
from apps.catalog.models import Airport, BaggagePolicy, CabinClass, Fare, Flight
from apps.catalog.pricing_preview import preview_quote, quote_to_dict
from apps.catalog.ranking import SORT_CHOICES

FLIGHT_NUMBER_RE = re.compile(r"^[A-Z0-9]{2}\d{1,4}$")


# ---------------------------------------------------------------- output
class AirportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Airport
        fields = ("iata_code", "name", "city", "country_code", "timezone")


class BaggagePolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = BaggagePolicy
        fields = ("cabin_bag_kg", "checked_pieces_included", "checked_kg_per_piece",
                  "extra_kg_price", "extra_piece_price", "extra_price_certainty")


class FareSerializer(serializers.ModelSerializer):
    baggage = BaggagePolicySerializer(read_only=True)

    class Meta:
        model = Fare
        fields = ("id", "cabin_class", "currency", "base_fare", "taxes", "seats_available", "is_refundable", "baggage")


class FareWithPreviewSerializer(FareSerializer):
    price_preview = serializers.SerializerMethodField()

    class Meta(FareSerializer.Meta):
        fields = FareSerializer.Meta.fields + ("price_preview",)

    def get_price_preview(self, fare) -> dict:
        """True-cost quote for ONE passenger with no extras (simulated)."""
        return quote_to_dict(preview_quote(fare, 1))


class FlightSerializer(serializers.ModelSerializer):
    airline = AirlineBriefSerializer(read_only=True)
    origin = AirportSerializer(read_only=True)
    destination = AirportSerializer(read_only=True)
    duration_minutes = serializers.IntegerField(read_only=True)
    stops = serializers.SerializerMethodField()
    departure_local = serializers.SerializerMethodField()
    arrival_local = serializers.SerializerMethodField()
    is_simulated = serializers.SerializerMethodField()

    class Meta:
        model = Flight
        fields = ("id", "airline", "flight_number", "origin", "destination", "departure_at", "arrival_at",
                  "departure_local", "arrival_local", "duration_minutes", "stops", "aircraft_type",
                  "status", "cancellation_reason", "data_source", "is_simulated")

    def get_stops(self, flight) -> int:
        return 0                     # MVP: direct flights only

    def get_departure_local(self, flight) -> str:
        return flight.departure_at.astimezone(ZoneInfo(flight.origin.timezone)).isoformat()

    def get_arrival_local(self, flight) -> str:
        return flight.arrival_at.astimezone(ZoneInfo(flight.destination.timezone)).isoformat()

    def get_is_simulated(self, flight) -> bool:
        return flight.data_source != "LIVE"


class FlightDetailSerializer(FlightSerializer):
    fares = FareWithPreviewSerializer(many=True, read_only=True)

    class Meta(FlightSerializer.Meta):
        fields = FlightSerializer.Meta.fields + ("fares",)


class SearchResultSerializer(serializers.Serializer):
    flight = FlightSerializer()
    fare = FareSerializer()
    passengers = serializers.IntegerField()
    price_quote = serializers.SerializerMethodField()

    def get_price_quote(self, result) -> dict:
        return quote_to_dict(result.quote)


# ---------------------------------------------------------------- search query
class FlightSearchQuerySerializer(serializers.Serializer):
    origin = serializers.CharField(help_text="Origin IATA code, e.g. CAI")
    destination = serializers.CharField(help_text="Destination IATA code, e.g. DXB")
    date = serializers.DateField(help_text="Departure date in the origin airport's local time (YYYY-MM-DD)")
    passengers = serializers.IntegerField(min_value=1, max_value=9, default=1)
    cabin = serializers.ChoiceField(choices=CabinClass.choices, default=CabinClass.ECONOMY)
    airline = serializers.CharField(required=False, allow_blank=True, help_text="Comma-separated airline codes")
    min_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False,
                                         help_text="Per passenger, all-in price")
    max_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False)
    departure_after = serializers.TimeField(required=False, help_text="Local time at origin, HH:MM")
    departure_before = serializers.TimeField(required=False, help_text="Local time at origin, HH:MM")
    sort = serializers.ChoiceField(choices=[(c, c) for c in SORT_CHOICES], default="price")

    def _airport(self, field, value):
        code = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", code):
            raise serializers.ValidationError("Use a 3-letter IATA airport code.")
        airport = Airport.objects.filter(iata_code=code).first()
        if airport is None:
            raise serializers.ValidationError(f"Unknown airport code '{code}'.")
        return airport

    def validate_origin(self, value):
        return self._airport("origin", value)

    def validate_destination(self, value):
        return self._airport("destination", value)

    def validate_airline(self, value):
        return tuple(code.strip().upper() for code in value.split(",") if code.strip())

    def validate(self, attrs):
        if attrs["origin"].pk == attrs["destination"].pk:
            raise serializers.ValidationError({"destination": ["Destination must differ from origin."]})
        low, high = attrs.get("min_price"), attrs.get("max_price")
        if low is not None and high is not None and low > high:
            raise serializers.ValidationError({"min_price": ["Must not be greater than max_price."]})
        return attrs


# ---------------------------------------------------------------- airline portal input
class BaggageInputSerializer(serializers.ModelSerializer):
    class Meta:
        model = BaggagePolicy
        fields = ("cabin_bag_kg", "checked_pieces_included", "checked_kg_per_piece",
                  "extra_kg_price", "extra_piece_price", "extra_price_certainty")


class FareInputSerializer(serializers.Serializer):
    cabin_class = serializers.ChoiceField(choices=CabinClass.choices)
    currency = serializers.CharField(default="USD", validators=[RegexValidator(r"^[A-Z]{3}$", "3-letter uppercase code.")])
    base_fare = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)
    taxes = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)
    seats_total = serializers.IntegerField(min_value=1, max_value=1000)
    is_refundable = serializers.BooleanField(default=False)
    baggage = BaggageInputSerializer()


class FlightCreateSerializer(serializers.Serializer):
    flight_number = serializers.CharField(max_length=8)
    origin = serializers.SlugRelatedField(slug_field="iata_code", queryset=Airport.objects.all())
    destination = serializers.SlugRelatedField(slug_field="iata_code", queryset=Airport.objects.all())
    departure_at = serializers.DateTimeField()
    arrival_at = serializers.DateTimeField()
    aircraft_type = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    fares = FareInputSerializer(many=True, allow_empty=False)

    def validate_flight_number(self, value):
        value = value.strip().upper()
        if not FLIGHT_NUMBER_RE.match(value):
            raise serializers.ValidationError("Use the airline code followed by 1-4 digits, e.g. X1101.")
        airline = self.context["airline"]
        if not value.startswith(airline.code):
            raise serializers.ValidationError(f"Flight numbers for your airline must start with {airline.code}.")
        return value

    def validate(self, attrs):
        if attrs["origin"].pk == attrs["destination"].pk:
            raise serializers.ValidationError({"destination": ["Destination must differ from origin."]})
        if attrs["arrival_at"] <= attrs["departure_at"]:
            raise serializers.ValidationError({"arrival_at": ["Arrival must be after departure."]})
        cabins = [fare["cabin_class"] for fare in attrs["fares"]]
        if len(cabins) != len(set(cabins)):
            raise serializers.ValidationError({"fares": ["Each cabin class may appear only once."]})
        return attrs


class FlightUpdateSerializer(serializers.Serializer):
    departure_at = serializers.DateTimeField(required=False)
    arrival_at = serializers.DateTimeField(required=False)
    aircraft_type = serializers.CharField(max_length=40, required=False, allow_blank=True)

    def validate(self, attrs):
        departure = attrs.get("departure_at", self.instance.departure_at)
        arrival = attrs.get("arrival_at", self.instance.arrival_at)
        if arrival <= departure:
            raise serializers.ValidationError({"arrival_at": ["Arrival must be after departure."]})
        return attrs


class FlightCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
