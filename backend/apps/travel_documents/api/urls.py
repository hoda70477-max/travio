from django.urls import path
from rest_framework.routers import SimpleRouter

from .readiness import ReadinessCheckView
from .views import TravelDocumentViewSet

router = SimpleRouter()
router.register(
    "travel-documents",
    TravelDocumentViewSet,
    basename="travel-document",
)

urlpatterns = [
    path(
        "travel-documents/readiness-check/",
        ReadinessCheckView.as_view(),
        name="travel-document-readiness-check",
    ),
] + router.urls
