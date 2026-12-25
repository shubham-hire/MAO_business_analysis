"""Validated audit event contracts and secret-redaction helpers."""

from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field

from app.schemas import ApiModel

_SENSITIVE_KEY = re.compile(r"password|token|secret|api_?key|authorization|credential|cookie", re.IGNORECASE)
_INLINE_SECRET = re.compile(
    r"(?i)\b(password|passwd|token|secret|api_?key|authorization|credential|cookie)"
    r"(\s*[=:]\s*)(Bearer\s+[^\s,;]+|\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
_INLINE_BEARER = re.compile(r"(?i)\b(Bearer\s+)[A-Za-z0-9._\-~+/]+=*")
_MAX_STRING = 400
_MAX_DEPTH = 5
_MAX_ITEMS = 25


class AuditOutcome(StrEnum):
    SUCCESS = "success"
    DENIED = "denied"
    FAILURE = "failure"


class AuditRecord(ApiModel):
    id: str
    timestamp: datetime
    actor_user_id: str | None = None
    actor_role: str = "user"
    action: str = Field(min_length=2, max_length=120)
    target_type: str = Field(min_length=1, max_length=80)
    target_id: str | None = Field(default=None, max_length=160)
    project_id: str | None = Field(default=None, max_length=160)
    outcome: AuditOutcome = AuditOutcome.SUCCESS
    ip_hash: str | None = Field(default=None, max_length=64)
    details: dict[str, Any] = Field(default_factory=dict)


def redact(value: Any, *, depth: int = 0) -> Any:
    """Recursively redact secrets and bound free text before persistence."""
    if depth > _MAX_DEPTH:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for index, (key, item) in enumerate(value.items()):
            if index >= _MAX_ITEMS:
                result["_truncated"] = True
                break
            if isinstance(key, str) and _SENSITIVE_KEY.search(key):
                result[key] = "[REDACTED]"
            else:
                result[str(key)] = redact(item, depth=depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [redact(item, depth=depth + 1) for item in list(value)[:_MAX_ITEMS]]
    if isinstance(value, str):
        cleaned = _INLINE_SECRET.sub(lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]", value)
        cleaned = _INLINE_BEARER.sub(lambda m: f"{m.group(1)}[REDACTED]", cleaned)
        if len(cleaned) > _MAX_STRING:
            return cleaned[: _MAX_STRING - 1].rstrip() + "…"
        return cleaned
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:_MAX_STRING]


__all__ = ["AuditOutcome", "AuditRecord", "redact"]
