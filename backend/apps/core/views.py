from django.db import connection
from django.http import JsonResponse
from rest_framework import serializers
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .exceptions import PROBLEM_JSON, build_problem


@extend_schema(
    responses={
        200: inline_serializer(
            name="HealthResponse",
            fields={
                "status": serializers.CharField(),
                "database": serializers.CharField(),
            },
        ),
        503: inline_serializer(
            name="HealthUnavailableResponse",
            fields={
                "status": serializers.CharField(),
                "database": serializers.CharField(),
            },
        ),
    }
)
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    """Liveness and database connectivity check."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:  # noqa: BLE001 - any database failure means "unavailable"
        return Response({"status": "unavailable", "database": "error"}, status=503)
    return Response({"status": "ok", "database": "ok"})


def server_error(request, *args, **kwargs):
    return JsonResponse(build_problem(500, "An unexpected error occurred."), status=500, content_type=PROBLEM_JSON)


def not_found(request, exception=None, *args, **kwargs):
    return JsonResponse(build_problem(404, "The requested resource was not found."), status=404, content_type=PROBLEM_JSON)
