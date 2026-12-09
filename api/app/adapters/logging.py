import json
import logging
import time
from collections.abc import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data: dict = {
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in ("method", "path", "status_code", "duration_ms"):
            if hasattr(record, field):
                data[field] = getattr(record, field)
        return json.dumps(data)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, logger: logging.Logger | None = None):
        super().__init__(app)
        self._logger = logger or logging.getLogger("scrumboard.api")

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start = time.monotonic()
        response = await call_next(request)
        duration_ms = round((time.monotonic() - start) * 1000, 2)

        record = logging.LogRecord(
            name="scrumboard.api",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg="request",
            args=(),
            exc_info=None,
        )
        record.method = request.method  # type: ignore[attr-defined]
        record.path = request.url.path  # type: ignore[attr-defined]
        record.status_code = response.status_code  # type: ignore[attr-defined]
        record.duration_ms = duration_ms  # type: ignore[attr-defined]
        self._logger.handle(record)
        return response
