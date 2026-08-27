"""
Request-id propagation for cross-service log traceability.

The same X-Request-ID is generated once at the edge (Next.js middleware) and
forwarded on every proxied call into Django. Binding it to a contextvar here
means every log line emitted while handling that request — regardless of
which view, serializer, or exception handler wrote it — carries the same id,
so `grep request_id=<id> logs` reconstructs the full call chain for one
user action even though the frontend and backend are separate processes.
"""

import json
import logging
from contextvars import ContextVar

_request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")
_user_id_ctx: ContextVar[str] = ContextVar("user_id", default="-")


def set_request_context(request_id: str, user_id: str = "-") -> None:
    _request_id_ctx.set(request_id)
    _user_id_ctx.set(user_id)


def get_request_id() -> str:
    return _request_id_ctx.get()


def set_user_id(user_id: str) -> None:
    _user_id_ctx.set(user_id)


class RequestIDLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id_ctx.get()
        record.user_id = _user_id_ctx.get()
        return True


class JSONLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
            "user_id": getattr(record, "user_id", "-"),
        }
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        extra = getattr(record, "extra_fields", None)
        if extra:
            payload.update(extra)
        return json.dumps(payload)
