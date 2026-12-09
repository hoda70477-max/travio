from django.db.models import ProtectedError
from rest_framework import mixins, viewsets
from rest_framework.permissions import IsAuthenticated

from apps.core.exceptions import Conflict
from apps.core.permissions import IsPassenger
from apps.passengers.models import Passenger

from .serializers import PassengerSerializer


class PassengerViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                       mixins.UpdateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """The traveller records of the signed-in account holder (never anyone else's)."""

    permission_classes = [IsAuthenticated, IsPassenger]
    serializer_class = PassengerSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Passenger.objects.none()
        return Passenger.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError as exc:
            raise Conflict("This passenger appears on a booking and cannot be deleted.") from exc
