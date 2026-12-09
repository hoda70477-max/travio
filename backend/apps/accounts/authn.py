"""Cookie-based refresh tokens, CSRF enforcement and token rotation.

Design (see README):
  * access token  -> JSON body, kept in memory by the SPA, sent as ``Authorization: Bearer``
  * refresh token -> HttpOnly cookie scoped to /api/v1/auth/, rotated on every use
  * CSRF          -> enforced only on the two endpoints that rely on the cookie (refresh, logout)
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.authentication import CSRFCheck
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.exceptions import Unauthorized

SESSION_EXPIRED = "Your session has expired. Please sign in again."


def issue_tokens(user):
    """Return ``(access_token, refresh_token)`` strings for ``user``."""
    refresh = RefreshToken.for_user(user)
    return str(refresh.access_token), str(refresh)


def access_lifetime_seconds():
    return int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds())


def set_refresh_cookie(response, token):
    response.set_cookie(
        settings.AUTH_REFRESH_COOKIE_NAME,
        token,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        path=settings.AUTH_REFRESH_COOKIE_PATH,
    )


def clear_refresh_cookie(response):
    response.delete_cookie(
        settings.AUTH_REFRESH_COOKIE_NAME,
        path=settings.AUTH_REFRESH_COOKIE_PATH,
        samesite=settings.AUTH_COOKIE_SAMESITE,
    )


def enforce_csrf(request):
    """Reject the request unless it carries a valid CSRF cookie + X-CSRFToken header pair."""
    check = CSRFCheck(lambda r: None)
    check.process_request(request._request)
    reason = check.process_view(request._request, None, (), {})
    if reason:
        raise PermissionDenied(f"CSRF check failed: {reason}")


def rotate_refresh_token(raw_token):
    """Validate a refresh token, blacklist it, and return ``(user, access, new_refresh)``."""
    try:
        refresh = RefreshToken(raw_token)       # checks signature, expiry and the blacklist
    except TokenError as exc:
        raise Unauthorized(SESSION_EXPIRED) from exc
    user = get_user_model().objects.filter(
        pk=refresh.payload.get(jwt_settings.USER_ID_CLAIM), is_active=True,
    ).first()
    if user is None:
        raise Unauthorized(SESSION_EXPIRED)
    refresh.blacklist()                         # the old token can never be used again
    access, new_refresh = issue_tokens(user)
    return user, access, new_refresh


def blacklist_refresh_token(raw_token):
    """Best-effort revoke of a single refresh token (used by logout)."""
    try:
        RefreshToken(raw_token).blacklist()
    except TokenError:
        pass


def revoke_all_refresh_tokens(user):
    """Sign the user out everywhere (used after a password change)."""
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)
