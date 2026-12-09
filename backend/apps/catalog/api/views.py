from django.db import transaction
from django.db.models import Prefetch, Q
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog import services
from apps.catalog.models import Airport, CabinClass, Fare, Flight
from apps.catalog.ranking import ResultFilters
from apps.catalog.search import SearchCriteria, search_flights
from apps.core.pagination import StandardPagination
from apps.core.permissions import IsAirlineStaff
from apps.servicing import services as servicing_services

from .serializers import (AirportSerializer, FareInputSerializer, FlightCancelSerializer, FlightCreateSerializer,
                          FlightDetailSerializer, FlightSearchQuerySerializer, FlightUpdateSerializer,
                          SearchResultSerializer)


def _flights_with_fares():
    fares = Fare.objects.select_related("baggage").order_by("cabin_class")
    return (Flight.objects.select_related("airline", "origin", "destination")
            .prefetch_related(Prefetch("fares", queryset=fares)))


class AirportListView(generics.ListAPIView):
    """Search airports by code, city or name: ``?q=cai``."""

    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = AirportSerializer

    def get_queryset(self):
        queryset = Airport.objects.all().order_by("iata_code")
        term = self.request.query_params.get("q", "").strip()
        if term:
            queryset = queryset.filter(
                Q(iata_code__iexact=term) | Q(city__icontains=term) | Q(name__icontains=term)
            )
        return queryset


class FlightSearchView(APIView):
    """Search direct flights. All fares are simulated demo data."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(parameters=[FlightSearchQuerySerializer], responses=SearchResultSerializer(many=True))
    def get(self, request):
        query = FlightSearchQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = query.validated_data
        criteria = SearchCriteria(
            origin=params["origin"], destination=params["destination"], date=params["date"],
            passengers=params["passengers"], cabin=params["cabin"], airlines=params.get("airline", ()),
            filters=ResultFilters(
                min_price=params.get("min_price"), max_price=params.get("max_price"),
                departure_after=params.get("departure_after"), departure_before=params.get("departure_before"),
                sort=params["sort"],
            ),
        )
        results = search_flights(criteria)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(results, request, view=self)
        return paginator.get_paginated_response(SearchResultSerializer(page, many=True).data)


class FlightDetailView(generics.RetrieveAPIView):
    """One flight with all cabins, baggage allowances and a simulated price preview."""

    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = FlightDetailSerializer
    queryset = _flights_with_fares()


class AirlineFlightViewSet(viewsets.ModelViewSet):
    """Airline portal: staff manage ONLY their own airline's flights. Flights are cancelled, never deleted."""

    permission_classes = [IsAuthenticated, IsAirlineStaff]
    http_method_names = ["get", "post", "patch", "put", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Flight.objects.none()
        return _flights_with_fares().filter(airline=self.request.user.airline_membership.airline)

    def get_serializer_class(self):
        return {"create": FlightCreateSerializer, "partial_update": FlightUpdateSerializer}.get(
            self.action, FlightDetailSerializer)

    def _detail(self, flight, status_code=status.HTTP_200_OK):
        flight = self.get_queryset().get(pk=flight.pk)           # reload with relations
        return Response(FlightDetailSerializer(flight).data, status=status_code)

    def create(self, request, *args, **kwargs):
        airline = request.user.airline_membership.airline
        serializer = FlightCreateSerializer(data=request.data, context={"airline": airline})
        serializer.is_valid(raise_exception=True)
        flight = services.create_flight(airline=airline, data=serializer.validated_data)
        return self._detail(flight, status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            return Response(status=status.HTTP_405_METHOD_NOT_ALLOWED)     # PUT on the flight itself is not offered
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        flight = self.get_object()
        serializer = FlightUpdateSerializer(flight, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        services.update_flight(flight, serializer.validated_data)
        return self._detail(flight)

    @extend_schema(request=FareInputSerializer, responses=FlightDetailSerializer)
    @action(detail=True, methods=["put"], url_path=r"fares/(?P<cabin>[A-Z_]+)")
    def upsert_fare(self, request, pk=None, cabin=None):
        """Create or replace the fare for one cabin of this flight."""
        if cabin not in CabinClass.values:
            raise ValidationError({"cabin": [f"Unknown cabin class. Choose from {', '.join(CabinClass.values)}."]})
        flight = self.get_object()
        if not isinstance(request.data, dict):
            raise ValidationError({"detail": ["Send a JSON object."]})
        serializer = FareInputSerializer(data={**request.data, "cabin_class": cabin})
        serializer.is_valid(raise_exception=True)
        services.upsert_fare(flight, serializer.validated_data)
        return self._detail(flight)

    @extend_schema(request=FlightCancelSerializer, responses=FlightDetailSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Cancel a scheduled flight. Affected passengers are notified and offered a full (simulated) refund."""
        flight = self.get_object()
        serializer = FlightCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            services.cancel_flight(flight, serializer.validated_data["reason"])
            flight.refresh_from_db()
            disruption = servicing_services.disrupt_flight_bookings(flight, actor=request.user)
        response = self._detail(flight)
        response.data["disruption"] = disruption
        return response
