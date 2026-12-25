"""Structured JSON logging with secret redaction and request correlation."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from app.audit.schemas import redact

_SENSITIVE_FIELDS = frozenset({"password", "authorization", "api_key", "token", "secret"})


class RedactingJSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
        }
        extra = getattr(record, "context", None)
        if isinstance(extra, dict):
            payload["context"] = redact(extra)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)[:1000]
        return json.dumps(payload, default=str)


def configure_logging(*, json_output: bool = False) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(RedactingJSONFormatter() if json_output else logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s"
    ))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    logging.getLogger("uvicorn.access").handlers = [handler]


def log_context(logger: logging.Logger, level: int, message: str, **context: Any) -> None:
    logger.log(level, message, extra={"context": {k: v for k, v in context.items() if k not in _SENSITIVE_FIELDS}})


__all__ = ["RedactingJSONFormatter", "configure_logging", "log_context"]
