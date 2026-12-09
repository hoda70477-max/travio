from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("bookings", views.BookingViewSet, basename="booking")
router.register("airline/bookings", views.AirlineBookingViewSet, basename="airline-booking")
router.register("admin/bookings", views.AdminBookingViewSet, basename="admin-booking")

urlpatterns = [path("pricing/quote/", views.QuoteView.as_view(), name="pricing-quote")] + router.urls
