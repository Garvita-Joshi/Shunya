"""CloudWatch-compatible structured JSON logging with correlation ID propagation."""

from __future__ import annotations

import contextvars
import json
import logging
import sys
import uuid
from datetime import datetime, timezone
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

_CORRELATION_ID_VAR: contextvars.ContextVar[str] = contextvars.ContextVar("correlation_id", default="-")


def get_correlation_id() -> str:
    return _CORRELATION_ID_VAR.get()


def set_correlation_id(cid: str | None = None) -> str:
    val = (cid or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
    _CORRELATION_ID_VAR.set(val)
    return val


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON suitable for AWS CloudWatch Logs Insights."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "correlation_id": getattr(record, "correlation_id", None) or get_correlation_id(),
            "message": record.getMessage(),
        }
        for extra_key in ("event", "session_id", "job_id", "wedding_id", "user_id", "duration_ms", "status_code"):
            val = getattr(record, extra_key, None)
            if val is not None:
                payload[extra_key] = val
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_structured_logging(level: str = "INFO", json_logs: bool = True) -> None:
    """Configure root shunya logger once without breaking uvicorn/pytest handlers."""
    logger = logging.getLogger("shunya")
    if getattr(logger, "_shunya_configured", False):
        return
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    handler = logging.StreamHandler(sys.stdout)
    if json_logs:
        handler.setFormatter(StructuredJsonFormatter())
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
    logger.addHandler(handler)
    logger.propagate = False
    setattr(logger, "_shunya_configured", True)


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Attach/propagate X-Correlation-ID on every HTTP request and response."""

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        incoming = request.headers.get("x-correlation-id") or request.headers.get("x-request-id")
        cid = set_correlation_id(incoming)
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = cid
        return response
