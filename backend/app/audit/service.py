"""Audit emission and query service with secret-safe IP/details handling."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any

from app.audit.repository import AuditQuery, AuditRepository
from app.observability.metrics import metrics
from app.audit.schemas import AuditOutcome, AuditRecord, redact


class AuditService:
    def __init__(self, repository: AuditRepository, *, hash_salt: str = "audit") -> None:
        self.repository = repository
        self._hash_salt = hash_salt

    def hash_ip(self, ip_address: str | None) -> str | None:
        if not ip_address:
            return None
        return hashlib.sha256(f"{self._hash_salt}:{ip_address.strip()}".encode()).hexdigest()[:16]

    async def record(
        self,
        action: str,
        *,
        actor_user_id: str | None = None,
        actor_role: str = "user",
        target_type: str,
        target_id: str | None = None,
        project_id: str | None = None,
        outcome: AuditOutcome | str = AuditOutcome.SUCCESS,
        details: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> AuditRecord:
        record = AuditRecord(
            id=f"audit-{uuid.uuid4().hex[:12]}",
            timestamp=datetime.now(timezone.utc),
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action=action,
            target_type=target_type,
            target_id=target_id,
            project_id=project_id,
            outcome=AuditOutcome(outcome),
            ip_hash=self.hash_ip(ip_address),
            details=redact(details or {}),
        )
        await self.repository.append(record)
        metrics.inc("audit_events_total", action=action)
        return record

    async def list(self, query: AuditQuery | None = None) -> list[AuditRecord]:
        return await self.repository.list(query or AuditQuery())

    async def count(self, query: AuditQuery | None = None) -> int:
        return await self.repository.count(query or AuditQuery())


__all__ = ["AuditService"]
