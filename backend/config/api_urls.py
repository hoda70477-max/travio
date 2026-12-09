from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.views import health

urlpatterns = [
    path("health/", health, name="health"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    path("", include("apps.accounts.api.urls")),
    path("", include("apps.airlines.api.urls")),
    path("", include("apps.catalog.api.urls")),
    path("", include("apps.passengers.api.urls")),
    path("", include("apps.bookings.api.urls")),
    path("", include("apps.payments.api.urls")),
    path("", include("apps.notifications.api.urls")),
path("", include("apps.travel_documents.api.urls")),
]
