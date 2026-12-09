from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("airline/flights", views.AirlineFlightViewSet, basename="airline-flight")

urlpatterns = [
    path("airports/", views.AirportListView.as_view(), name="airport-list"),
    path("flights/search/", views.FlightSearchView.as_view(), name="flight-search"),
    path("flights/<uuid:pk>/", views.FlightDetailView.as_view(), name="flight-detail"),
] + router.urls
