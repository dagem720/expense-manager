import logging
import time
import uuid

from .logging_utils import set_request_context

logger = logging.getLogger("expense_manager")

REQUEST_ID_HEADER = "HTTP_X_REQUEST_ID"
RESPONSE_ID_HEADER = "X-Request-ID"


class RequestIDMiddleware:
    """Binds an X-Request-ID (inbound or freshly generated) to every log line
    emitted while handling this request, and echoes it back to the caller."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = request.META.get(REQUEST_ID_HEADER) or str(uuid.uuid4())
        request.request_id = request_id
        set_request_context(request_id)

        response = self.get_response(request)

        response[RESPONSE_ID_HEADER] = request_id
        return response


class RequestLoggingMiddleware:
    """Logs one structured line per request: who, what, how long, what status."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.monotonic()
        response = self.get_response(request)
        duration_ms = round((time.monotonic() - start) * 1000, 2)

        logger.info(
            "request completed",
            extra={
                "extra_fields": {
                    "method": request.method,
                    "path": request.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            },
        )
        return response
