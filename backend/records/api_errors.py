"""One error shape for the whole API: {"detail": str, "code": str, "fields": {...}}."""
from __future__ import annotations

import math

from rest_framework import exceptions
from rest_framework.views import exception_handler as drf_exception_handler


def _first_message(value) -> str:
    if isinstance(value, dict):
        for item in value.values():
            return _first_message(item)
        return ""
    if isinstance(value, (list, tuple)):
        return _first_message(value[0]) if value else ""
    return str(value)


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, exceptions.Throttled):
        wait = math.ceil(exc.wait) if exc.wait else None
        detail = f"Too many tries. Wait {wait} seconds and try again." if wait else "Too many tries. Wait a moment and try again."
        response.data = {"detail": detail, "code": "throttled"}
    elif isinstance(exc, exceptions.ValidationError):
        data = exc.detail
        fields = {key: _first_message(value) for key, value in data.items()} if isinstance(data, dict) else {}
        fields.pop("non_field_errors", None)
        response.data = {"detail": _first_message(data) or "Check the form and try again.", "code": "invalid", "fields": fields}
    elif isinstance(exc, exceptions.NotAuthenticated):
        response.data = {"detail": "Please sign in.", "code": "not_authenticated"}
    elif isinstance(exc, exceptions.PermissionDenied) and "CSRF" in str(exc.detail):
        response.data = {"detail": "Your session expired. Refresh the page and try again.", "code": "csrf_failed"}
    elif isinstance(exc, exceptions.NotFound):
        response.data = {"detail": str(exc.detail) if str(exc.detail) != "Not found." else "Not found.", "code": "not_found"}
    else:
        detail = response.data.get("detail") if isinstance(response.data, dict) else None
        response.data = {"detail": str(detail or exc), "code": getattr(exc, "default_code", "error")}
    return response
