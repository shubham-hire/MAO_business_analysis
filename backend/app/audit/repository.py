"""Append-only audit log repositories (memory + SQLAlchemy Core)."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from sqlalchemy import asc, func, select

from app.audit.schemas import AuditOutcome, AuditRecord
from app.infrastructure.metadata import audit_logs_table, build_engine, create_all


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class AuditQuery:
    actor_user_id: str | None = None
    action: str | None = None
    target_type: str | None = None
    target_id: str | None = None
    project_id: str | None = None
    outcome: str | None = None
    since: datetime | None = None
    until: datetime | None = None
    limit: int = 100


class AuditRepository(Protocol):
    async def append(self, record: AuditRecord) -> None: ...

    async def list(self, query: AuditQuery) -> list[AuditRecord]: ...

    async def count(self, query: AuditQuery | None = None) -> int: ...


class MemoryAuditRepository:
    def __init__(self) -> None:
        self._records: list[AuditRecord] = []
        self._lock = asyncio.Lock()

    async def append(self, record: AuditRecord) -> None:
        async with self._lock:
            self._records.append(record.model_copy(deep=True))

    async def list(self, query: AuditQuery) -> list[AuditRecord]:
        async with self._lock:
            return _filter(self._records, query)

    async def count(self, query: AuditQuery | None = None) -> int:
        async with self._lock:
            active = query or AuditQuery()
            return sum(1 for record in self._records if _matches(record, active))


class SqlAuditRepository:
    """Append-only: intentionally exposes no update or delete methods."""

    def __init__(self, database_url: str) -> None:
        self._engine = build_engine(database_url)
        create_all(self._engine)
        self._lock = asyncio.Lock()

    async def append(self, record: AuditRecord) -> None:
        async with self._lock:
            with self._engine.begin() as connection:
                connection.execute(audit_logs_table.insert().values(
                    id=record.id,
                    timestamp=record.timestamp,
                    actor_user_id=record.actor_user_id,
                    actor_role=record.actor_role,
                    action=record.action,
                    target_type=record.target_type,
                    target_id=record.target_id,
                    project_id=record.project_id,
                    outcome=record.outcome.value,
                    ip_hash=record.ip_hash,
                    details=json.dumps(record.details, default=str),
                ))

    async def list(self, query: AuditQuery) -> list[AuditRecord]:
        async with self._lock:
            statement = select(audit_logs_table).order_by(asc(audit_logs_table.c.timestamp))
            column = audit_logs_table.c
            if query.actor_user_id:
                statement = statement.where(column.actor_user_id == query.actor_user_id)
            if query.action:
                statement = statement.where(column.action == query.action)
            if query.target_type:
                statement = statement.where(column.target_type == query.target_type)
            if query.target_id:
                statement = statement.where(column.target_id == query.target_id)
            if query.project_id:
                statement = statement.where(column.project_id == query.project_id)
            if query.outcome:
                statement = statement.where(column.outcome == query.outcome)
            if query.since:
                statement = statement.where(column.timestamp >= query.since)
            if query.until:
                statement = statement.where(column.timestamp <= query.until)
            statement = statement.limit(max(1, min(query.limit, 500)))
            with self._engine.connect() as connection:
                rows = connection.execute(statement).all()
            return [
                AuditRecord(
                    id=row.id,
                    timestamp=_utc(row.timestamp),
                    actor_user_id=row.actor_user_id,
                    actor_role=row.actor_role,
                    action=row.action,
                    target_type=row.target_type,
                    target_id=row.target_id,
                    project_id=row.project_id,
                    outcome=AuditOutcome(row.outcome),
                    ip_hash=row.ip_hash,
                    details=json.loads(row.details or "{}"),
                )
                for row in rows
            ]

    async def count(self, query: AuditQuery | None = None) -> int:
        async with self._lock:
            active = query or AuditQuery()
            statement = select(func.count()).select_from(audit_logs_table)
            column = audit_logs_table.c
            if active.actor_user_id:
                statement = statement.where(column.actor_user_id == active.actor_user_id)
            if active.action:
                statement = statement.where(column.action == active.action)
            if active.target_type:
                statement = statement.where(column.target_type == active.target_type)
            if active.target_id:
                statement = statement.where(column.target_id == active.target_id)
            if active.project_id:
                statement = statement.where(column.project_id == active.project_id)
            if active.outcome:
                statement = statement.where(column.outcome == active.outcome)
            if active.since:
                statement = statement.where(column.timestamp >= active.since)
            if active.until:
                statement = statement.where(column.timestamp <= active.until)
            with self._engine.connect() as connection:
                return int(connection.execute(statement).scalar_one())


def _matches(record: AuditRecord, query: AuditQuery) -> bool:
    if query.actor_user_id and record.actor_user_id != query.actor_user_id:
        return False
    if query.action and record.action != query.action:
        return False
    if query.target_type and record.target_type != query.target_type:
        return False
    if query.target_id and record.target_id != query.target_id:
        return False
    if query.project_id and record.project_id != query.project_id:
        return False
    if query.outcome and record.outcome.value != query.outcome:
        return False
    if query.since and record.timestamp < query.since:
        return False
    if query.until and record.timestamp > query.until:
        return False
    return True


def _filter(records: list[AuditRecord], query: AuditQuery) -> list[AuditRecord]:
    matches = [record for record in records if _matches(record, query)]
    return matches[: max(1, min(query.limit, 500))]


__all__ = [
    "AuditQuery",
    "AuditRepository",
    "MemoryAuditRepository",
    "SqlAuditRepository",
]
