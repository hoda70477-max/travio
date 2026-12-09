from rest_framework import mixins, viewsets
from rest_framework.permissions import IsAuthenticated

from apps.core.permissions import IsPassenger
from apps.travel_documents.models import TravelDocument
from .serializers import TravelDocumentSerializer


class TravelDocumentViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsAuthenticated, IsPassenger]
    serializer_class = TravelDocumentSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TravelDocument.objects.none()

        return (
            TravelDocument.objects
            .filter(passenger__owner=self.request.user)
            .select_related("passenger")
        )
