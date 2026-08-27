from rest_framework.response import Response

from .logging_utils import get_request_id

_ENVELOPE_KEYS = {"success", "data", "error", "meta"}


class EnvelopeMixin:
    """
    Wraps every response — success or error — in one consistent shape:

        {"success": bool, "data": <payload|null>, "error": <obj|null>, "meta": {"request_id": ...}}

    Applied in `finalize_response`, so `response.data` (what tests assert on)
    and the actual bytes sent over the wire always agree — unlike wrapping in
    a custom renderer, where `.data` would stay unwrapped until render time.
    The error path (core.exceptions.envelope_exception_handler) already
    builds this exact shape before `finalize_response` runs, so it's detected
    here and passed through untouched.
    """

    def finalize_response(self, request, response, *args, **kwargs):
        # A 204 (or any body-forbidden status) must not gain a body — giving
        # it a JSON envelope here breaks HTTP framing for clients that treat
        # such statuses as strictly bodyless (observed as connection-reuse
        # corruption through Next.js's proxy on expense deletion).
        if (
            isinstance(response, Response)
            and response.status_code != 204
            and not (isinstance(response.data, dict) and _ENVELOPE_KEYS.issubset(response.data))
        ):
            response.data = {
                "success": True,
                "data": response.data,
                "error": None,
                "meta": {"request_id": get_request_id()},
            }
        return super().finalize_response(request, response, *args, **kwargs)
