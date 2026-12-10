"""Settings shared by every environment. Secrets come from environment variables only."""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]      # .../backend
REPO_ROOT = BASE_DIR.parent
load_dotenv(REPO_ROOT / ".env")                      # repo-root .env (never committed)


def env_bool(name, default=False):
    value = os.environ.get(name)
    return default if value is None else value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "apps.core",
    "apps.accounts",
    "apps.airlines",
    "apps.catalog",
    "apps.passengers",
    "apps.bookings",
    "apps.payments",
    "apps.servicing",
    "apps.notifications",
    "apps.audit",
    "apps.travel_documents",
    "corsheaders",

]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "travio"),
        "USER": os.environ.get("POSTGRES_USER", "travio"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

AUTH_USER_MODEL = "accounts.User"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Authentication -------------------------------------------------------
# Access token: short-lived JWT, kept in memory by the frontend, sent as "Authorization: Bearer".
# Refresh token: HttpOnly cookie scoped to the auth endpoints. Rotated on every use.
AUTH_COOKIE_SECURE = env_bool("AUTH_COOKIE_SECURE", False)      # must be True behind HTTPS
AUTH_COOKIE_SAMESITE = "Lax"
AUTH_REFRESH_COOKIE_NAME = "travio_refresh"
AUTH_REFRESH_COOKIE_PATH = "/api/v1/auth/"

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(os.environ.get("ACCESS_TOKEN_MINUTES", "15"))),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(os.environ.get("REFRESH_TOKEN_DAYS", "7"))),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# CSRF: the frontend reads the (non-HttpOnly) csrftoken cookie and echoes it in X-CSRFToken.
# Only the cookie-dependent endpoints (refresh, logout) enforce it.
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = AUTH_COOKIE_SECURE
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
)
CORS_ALLOW_CREDENTIALS = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = AUTH_COOKIE_SECURE

# --- REST framework / API docs -------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "EXCEPTION_HANDLER": "apps.core.exceptions.problem_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_RATES": {"login": "10/min", "register": "20/hour"},
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}
SPECTACULAR_SETTINGS = {
    "TITLE": "TRAVIO API",
    "DESCRIPTION": (
        "TRAVIO flight booking platform. ALL flight, fare, baggage, airline and policy data is "
        "SIMULATED demo data. Nothing here is a live airline quote."
    ),
    "VERSION": "0.2.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# --- Business configuration (simulated, replaceable by admin-managed rules later) ---
TRAVIO_FEES = {
    "SERVICE_FEE": {"kind": "FIXED_PER_PASSENGER", "value": "5.00"},
    "PAYMENT_FEE_CARD": {"kind": "PERCENT", "value": "2.5"},
    "PLATFORM_CANCELLATION_FEE": {"kind": "FIXED_PER_BOOKING", "value": "15.00"},
}

# Booking rules. HOLD_MINUTES: how long seats are held for an unpaid booking.
TRAVIO_BOOKING = {"HOLD_MINUTES": 30, "CLOSES_HOURS_BEFORE_DEPARTURE": 2, "MIN_AGE": 12}

# SIMULATED cancellation policy: the penalty tier is chosen by hours left before departure.
TRAVIO_CANCELLATION_POLICY = {
    "is_simulated": True,
    "tiers": [
        {"min_hours": 72, "kind": "PERCENT", "value": "10"},
        {"min_hours": 24, "kind": "FIXED", "value": "60.00"},
        {"min_hours": 0, "kind": "PERCENT", "value": "100"},
    ],
}

# Lets the demo UI choose "payment declined" outcomes on the SIMULATED gateway. Turn OFF outside demos.
TRAVIO_SIMULATION_CONTROLS = env_bool("TRAVIO_SIMULATION_CONTROLS", True)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
}
