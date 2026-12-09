"""API error format: RFC 7807-style ``application/problem+json`` bodies."""
from http import HTTPStatus

from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler as drf_exception_handler

PROBLEM_JSON = "application/problem+json"


class Unauthorized(APIException):
    """401 for views that have no authentication classes (login, refresh)."""

    status_code = 401
    default_detail = "Authentication failed."
    default_code = "unauthorized"


class Conflict(APIException):
    status_code = 409
    default_detail = "The request conflicts with the current state of the resource."
    default_code = "conflict"


def build_problem(status_code, detail, errors=None):
    try:
        title = HTTPStatus(status_code).phrase
    except ValueError:
        title = "Error"
    body = {"type": "about:blank", "title": title, "status": status_code, "detail": detail}
    if errors is not None:
        body["errors"] = errors
    return body


def problem_exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        return None
    data = response.data
    if isinstance(data, dict) and set(data) == {"detail"}:
        body = build_problem(response.status_code, str(data["detail"]))
    else:
        errors = data if isinstance(data, dict) else {"non_field_errors": data}
        body = build_problem(response.status_code, "One or more fields are invalid.", errors)
    response.data = body
    response.content_type = PROBLEM_JSON
    return response
