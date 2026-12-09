from rest_framework.routers import SimpleRouter

from .views import PassengerViewSet

router = SimpleRouter()
router.register("passengers", PassengerViewSet, basename="passenger")
urlpatterns = router.urls
