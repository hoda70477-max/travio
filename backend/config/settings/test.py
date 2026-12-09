"""Test settings. Uses in-memory SQLite by default so tests run anywhere.

Set TRAVIO_TEST_DB=postgres to run the tests against PostgreSQL instead
(pytest-django then creates and destroys a separate ``test_<name>`` database).
"""
import os

from .base import *  # noqa: F401,F403
from .base import REST_FRAMEWORK

SECRET_KEY = "test-only-key-never-use-outside-tests-0123456789abcdef"
DEBUG = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]   # fast; tests only
AUTH_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SESSION_COOKIE_SECURE = False
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {"login": "10000/min", "register": "10000/min"}}

if os.environ.get("TRAVIO_TEST_DB", "sqlite") != "postgres":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
