import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from .logging_utils import get_request_id

logger = logging.getLogger("expense_manager")

_CODE_BY_STATUS = {
    400: "validation_error",
    401: "not_authenticated",
    403: "permission_denied",
    404: "not_found",
    405: "method_not_allowed",
    429: "throttled",
    500: "internal_error",
}

_DEFAULT_MESSAGE_BY_STATUS = {
    400: "The request could not be processed as sent.",
    401: "Authentication credentials were missing or invalid.",
    403: "You do not have permission to perform this action.",
    404: "The requested resource was not found.",
    405: "This method is not allowed on this endpoint.",
    429: "Too many requests — please try again shortly.",
    500: "An unexpected error occurred.",
}


def _extract_code(exc):
    """DRF gives plain (non-field) exceptions like AuthenticationFailed or a
    custom PermissionDenied subclass an ErrorDetail `.detail` carrying a
    `.code` — e.g. "email_not_verified" — so the frontend can branch on it
    instead of string-matching a message. Field-level ValidationErrors have
    a dict detail instead, where a single top-level code doesn't apply."""
    detail = getattr(exc, "detail", None)
    code = getattr(detail, "code", None)
    return code if isinstance(code, str) else None


def _extract_message(exc, details, status_code):
    """Prefer the exception's actual message over the generic per-status
    text — e.g. "Invalid email or password." instead of a generic
    "Authentication credentials were missing or invalid." for every 401."""
    detail = getattr(exc, "detail", None)
    if isinstance(detail, str):
        return str(detail)
    if isinstance(details, dict) and isinstance(details.get("detail"), str):
        return details["detail"]
    return _DEFAULT_MESSAGE_BY_STATUS.get(status_code, "An error occurred.")


def _build_envelope(status_code, details, message=None, code=None):
    code = code or _CODE_BY_STATUS.get(status_code, "error")
    return {
        "success": False,
        "data": None,
        "error": {
            "code": code,
            "message": message or _DEFAULT_MESSAGE_BY_STATUS.get(status_code, "An error occurred."),
            "details": details,
        },
        "meta": {"request_id": get_request_id()},
    }


def envelope_exception_handler(exc, context):
    """
    Central DRF exception handler: turns every error (validation, auth,
    permission, not-found, throttling, or an uncaught server error) into the
    same {"success": false, "error": {code, message, details}} shape so
    frontend error handling and log investigation both have one format to
    reason about, instead of DRF's default ad-hoc per-exception shapes.
    """
    response = drf_exception_handler(exc, context)

    if response is not None:
        message = _extract_message(exc, response.data, response.status_code)
        code = _extract_code(exc)
        response.data = _build_envelope(response.status_code, response.data, message=message, code=code)
        return response

    # Unhandled, non-DRF exception — log it with the request_id already bound
    # by RequestIDMiddleware, and never leak internals to the client.
    logger.exception("unhandled exception", extra={"extra_fields": {}})
    return Response(
        _build_envelope(status.HTTP_500_INTERNAL_SERVER_ERROR, details=None),
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
