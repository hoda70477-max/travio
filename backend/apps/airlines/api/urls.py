from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import AdminAirlineViewSet, PublicAirlineListView

router = SimpleRouter()
router.register("admin/airlines", AdminAirlineViewSet, basename="admin-airline")

urlpatterns = [path("airlines/", PublicAirlineListView.as_view(), name="airline-list")] + router.urls
