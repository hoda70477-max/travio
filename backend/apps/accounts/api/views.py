from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login
from django.conf import settings
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts import authn, services
from apps.core.exceptions import PROBLEM_JSON, Unauthorized, build_problem

from .serializers import (AuthSuccessSerializer, LoginSerializer, MeSerializer, PasswordChangeSerializer,
                          RegisterSerializer)


def _auth_response(user, access, refresh, status_code=status.HTTP_200_OK):
    response = Response(
        {"access": access, "expires_in": authn.access_lifetime_seconds(), "user": MeSerializer(user).data},
        status=status_code,
    )
    authn.set_refresh_cookie(response, refresh)
    return response


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """Sets the ``csrftoken`` cookie. The SPA calls this once at start-up."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(responses={200: None})
    def get(self, request):
        return Response({"detail": "CSRF cookie set."})


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    @extend_schema(request=RegisterSerializer, responses={201: AuthSuccessSerializer})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.register_passenger(**serializer.validated_data)
        access, refresh = authn.issue_tokens(user)
        return _auth_response(user, access, refresh, status.HTTP_201_CREATED)


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(request=LoginSerializer, responses={200: AuthSuccessSerializer})
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request=request._request,
            email=serializer.validated_data["email"].strip().lower(),
            password=serializer.validated_data["password"],
        )
        if user is None:    # same message for unknown email, wrong password and inactive account
            raise Unauthorized("Incorrect email or password.")
        update_last_login(None, user)
        access, refresh = authn.issue_tokens(user)
        return _auth_response(user, access, refresh)


class RefreshView(APIView):
    """Exchange the refresh cookie for a new access token. Requires CSRF; rotates the cookie."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(request=None, responses={200: AuthSuccessSerializer})
    def post(self, request):
        authn.enforce_csrf(request)
        raw = request.COOKIES.get(settings.AUTH_REFRESH_COOKIE_NAME)
        try:
            if not raw:
                raise Unauthorized(authn.SESSION_EXPIRED)
            user, access, refresh = authn.rotate_refresh_token(raw)
        except Unauthorized as exc:
            response = Response(build_problem(401, str(exc.detail)), status=401, content_type=PROBLEM_JSON)
            authn.clear_refresh_cookie(response)
            return response
        return _auth_response(user, access, refresh)


class LogoutView(APIView):
    """Revoke the refresh token and clear the cookie. Requires CSRF. Always 204."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        authn.enforce_csrf(request)
        raw = request.COOKIES.get(settings.AUTH_REFRESH_COOKIE_NAME)
        if raw:
            authn.blacklist_refresh_token(raw)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        authn.clear_refresh_cookie(response)
        return response


class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=PasswordChangeSerializer, responses={204: None})
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        authn.revoke_all_refresh_tokens(request.user)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        authn.clear_refresh_cookie(response)
        return response


class MeView(generics.RetrieveUpdateAPIView):
    """The signed-in user's account and profile."""

    serializer_class = MeSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        services.ensure_profile(self.request.user)
        return self.request.user
