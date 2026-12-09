from drf_spectacular.utils import extend_schema
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.airlines import services
from apps.airlines.models import Airline
from apps.core.permissions import IsAdminRole

from .serializers import AirlineBriefSerializer, AirlineSerializer, StaffCreateSerializer, StaffUserSerializer


class PublicAirlineListView(generics.ListAPIView):
    """Active airlines (for search filters)."""

    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = AirlineBriefSerializer
    queryset = Airline.objects.filter(is_active=True).order_by("name")


class AdminAirlineViewSet(viewsets.ModelViewSet):
    """Administrator: manage airlines and create airline-staff accounts. Airlines are never deleted."""

    permission_classes = [IsAuthenticated, IsAdminRole]
    serializer_class = AirlineSerializer
    queryset = Airline.objects.all().order_by("name")
    http_method_names = ["get", "post", "patch", "head", "options"]

    @extend_schema(request=StaffCreateSerializer, responses={201: StaffUserSerializer})
    @action(detail=True, methods=["post"], url_path="staff")
    def create_staff(self, request, pk=None):
        airline = self.get_object()
        serializer = StaffCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.create_airline_staff(airline=airline, **serializer.validated_data)
        return Response(StaffUserSerializer(user).data, status=status.HTTP_201_CREATED)
