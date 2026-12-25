"""Persistence for worker job records, leases and idempotency keys."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol

from sqlalchemy import select, update

from app.infrastructure.metadata import build_engine, create_all, worker_jobs_table


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


@dataclass
class WorkerJobRecord:
    id: str
    queue: str
    owner_id: str
    project_id: str | None
    payload: dict
    idempotency_key: str
    status: str = "queued"
    attempts: int = 0
    lease_owner: str | None = None
    lease_expires_at: datetime | None = None
    heartbeat_at: datetime | None = None
    error_code: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class WorkerJobRepository(Protocol):
    async def create(self, record: WorkerJobRecord) -> bool: ...

    async def get(self, job_id: str) -> WorkerJobRecord | None: ...

    async def by_idempotency_key(self, key: str) -> WorkerJobRecord | None: ...

    async def claim(self, job_id: str, consumer_id: str, lease_seconds: float) -> WorkerJobRecord | None: ...

    async def heartbeat(self, job_id: str, consumer_id: str, lease_seconds: float) -> bool: ...

    async def finish(self, job_id: str, status: str, error_code: str | None = None) -> None: ...

    async def expired_leases(self, now: datetime | None = None) -> list[WorkerJobRecord]: ...


class MemoryWorkerJobRepository:
    def __init__(self) -> None:
        self._by_id: dict[str, WorkerJobRecord] = {}
        self._by_key: dict[str, str] = {}
        self._lock = asyncio.Lock()

    async def create(self, record: WorkerJobRecord) -> bool:
        async with self._lock:
            if record.idempotency_key in self._by_key:
                return False
            now = datetime.now(timezone.utc)
            stored = WorkerJobRecord(**{**record.__dict__, "created_at": now, "updated_at": now})
            self._by_id[stored.id] = stored
            self._by_key[stored.idempotency_key] = stored.id
            return True

    async def get(self, job_id: str) -> WorkerJobRecord | None:
        async with self._lock:
            return self._by_id.get(job_id)

    async def by_idempotency_key(self, key: str) -> WorkerJobRecord | None:
        async with self._lock:
            job_id = self._by_key.get(key)
            return self._by_id.get(job_id) if job_id else None

    async def claim(self, job_id: str, consumer_id: str, lease_seconds: float) -> WorkerJobRecord | None:
        async with self._lock:
            record = self._by_id.get(job_id)
            if record is None or record.status not in {"queued", "retrying"}:
                return None
            now = datetime.now(timezone.utc)
            record.status = "running"
            record.attempts += 1
            record.lease_owner = consumer_id
            record.lease_expires_at = now + timedelta(seconds=lease_seconds)
            record.heartbeat_at = now
            record.updated_at = now
            return record

    async def heartbeat(self, job_id: str, consumer_id: str, lease_seconds: float) -> bool:
        async with self._lock:
            record = self._by_id.get(job_id)
            now = datetime.now(timezone.utc)
            if record is None or record.status != "running" or record.lease_owner != consumer_id:
                return False
            record.lease_expires_at = now + timedelta(seconds=lease_seconds)
            record.heartbeat_at = now
            record.updated_at = now
            return True

    async def finish(self, job_id: str, status: str, error_code: str | None = None) -> None:
        async with self._lock:
            record = self._by_id.get(job_id)
            if record is None:
                return
            record.status = status
            record.error_code = error_code
            record.lease_owner = None
            record.lease_expires_at = None
            record.updated_at = datetime.now(timezone.utc)

    async def expired_leases(self, now: datetime | None = None) -> list[WorkerJobRecord]:
        cutoff = _utc(now or datetime.now(timezone.utc))
        async with self._lock:
            return [
                record for record in self._by_id.values()
                if record.status == "running"
                and record.lease_expires_at is not None
                and _utc(record.lease_expires_at) <= cutoff
            ]


class SqlWorkerJobRepository:
    def __init__(self, database_url: str) -> None:
        self._engine = build_engine(database_url)
        create_all(self._engine)
        self._lock = asyncio.Lock()

    @staticmethod
    def _load(row) -> WorkerJobRecord:
        return WorkerJobRecord(
            id=row.id,
            queue=row.queue,
            owner_id=row.owner_id,
            project_id=row.project_id,
            payload=json.loads(row.payload),
            idempotency_key=row.idempotency_key,
            status=row.status,
            attempts=row.attempts,
            lease_owner=row.lease_owner,
            lease_expires_at=_utc(row.lease_expires_at) if row.lease_expires_at else None,
            heartbeat_at=_utc(row.heartbeat_at) if row.heartbeat_at else None,
            error_code=row.error_code,
            created_at=_utc(row.created_at) if row.created_at else None,
            updated_at=_utc(row.updated_at) if row.updated_at else None,
        )

    async def create(self, record: WorkerJobRecord) -> bool:
        async with self._lock:
            with self._engine.connect() as connection:
                existing = connection.execute(
                    select(worker_jobs_table.c.id).where(
                        worker_jobs_table.c.idempotency_key == record.idempotency_key
                    )
                ).first()
                if existing is not None:
                    return False
            now = datetime.now(timezone.utc)
            with self._engine.begin() as connection:
                connection.execute(worker_jobs_table.insert().values(
                    id=record.id,
                    queue=record.queue,
                    owner_id=record.owner_id,
                    project_id=record.project_id,
                    payload=json.dumps(record.payload),
                    idempotency_key=record.idempotency_key,
                    status=record.status,
                    attempts=record.attempts,
                    created_at=now,
                    updated_at=now,
                ))
            return True

    async def get(self, job_id: str) -> WorkerJobRecord | None:
        with self._engine.connect() as connection:
            row = connection.execute(
                select(worker_jobs_table).where(worker_jobs_table.c.id == job_id)
            ).first()
        return self._load(row) if row else None

    async def by_idempotency_key(self, key: str) -> WorkerJobRecord | None:
        with self._engine.connect() as connection:
            row = connection.execute(
                select(worker_jobs_table).where(worker_jobs_table.c.idempotency_key == key)
            ).first()
        return self._load(row) if row else None

    async def claim(self, job_id: str, consumer_id: str, lease_seconds: float) -> WorkerJobRecord | None:
        async with self._lock:
            now = datetime.now(timezone.utc)
            with self._engine.begin() as connection:
                result = connection.execute(
                    update(worker_jobs_table)
                    .where(
                        (worker_jobs_table.c.id == job_id)
                        & (worker_jobs_table.c.status.in_(["queued", "retrying"]))
                    )
                    .values(
                        status="running",
                        attempts=worker_jobs_table.c.attempts + 1,
                        lease_owner=consumer_id,
                        lease_expires_at=now + timedelta(seconds=lease_seconds),
                        heartbeat_at=now,
                        updated_at=now,
                    )
                )
                if result.rowcount != 1:
                    return None
                row = connection.execute(
                    select(worker_jobs_table).where(worker_jobs_table.c.id == job_id)
                ).first()
            return self._load(row) if row else None

    async def heartbeat(self, job_id: str, consumer_id: str, lease_seconds: float) -> bool:
        now = datetime.now(timezone.utc)
        with self._engine.begin() as connection:
            result = connection.execute(
                update(worker_jobs_table)
                .where(
                    (worker_jobs_table.c.id == job_id)
                    & (worker_jobs_table.c.status == "running")
                    & (worker_jobs_table.c.lease_owner == consumer_id)
                )
                .values(
                    lease_expires_at=now + timedelta(seconds=lease_seconds),
                    heartbeat_at=now,
                    updated_at=now,
                )
            )
        return result.rowcount == 1

    async def finish(self, job_id: str, status: str, error_code: str | None = None) -> None:
        with self._engine.begin() as connection:
            connection.execute(
                update(worker_jobs_table)
                .where(worker_jobs_table.c.id == job_id)
                .values(
                    status=status,
                    error_code=error_code,
                    lease_owner=None,
                    lease_expires_at=None,
                    updated_at=datetime.now(timezone.utc),
                )
            )

    async def expired_leases(self, now: datetime | None = None) -> list[WorkerJobRecord]:
        cutoff = _utc(now or datetime.now(timezone.utc))
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(worker_jobs_table).where(
                    (worker_jobs_table.c.status == "running")
                    & (worker_jobs_table.c.lease_expires_at <= cutoff)
                )
            ).all()
        return [self._load(row) for row in rows]


__all__ = ["MemoryWorkerJobRepository", "SqlWorkerJobRepository", "WorkerJobRecord", "WorkerJobRepository"]
