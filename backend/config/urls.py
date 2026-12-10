from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

handler404 = "apps.core.views.not_found"
handler500 = "apps.core.views.server_error"

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/v1/", include("config.api_urls")),
    path("", TemplateView.as_view(template_name="index.html"), name="frontend"),
]
