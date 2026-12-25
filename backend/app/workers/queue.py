"""Job queue protocol with in-memory and durable Redis Streams implementations."""

from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import AsyncIterator, Protocol

from app.config import Settings
from app.workers.jobs import MemoryWorkerJobRepository, SqlWorkerJobRepository, WorkerJobRecord, WorkerJobRepository


@dataclass(frozen=True)
class Job:
    id: str
    queue: str
    kind: str  # research_run | agent_execution
    owner_id: str
    project_id: str | None
    payload: dict
    idempotency_key: str


@dataclass(frozen=True)
class JobLease:
    job: Job
    lease_token: str
    consumer_id: str
    attempts: int


class JobQueue(Protocol):
    async def enqueue(self, job: Job) -> str: ...

    async def claim(self, queue: str, consumer_id: str, visibility_timeout: float) -> JobLease | None: ...

    async def ack(self, lease: JobLease) -> None: ...

    async def fail(self, lease: JobLease, error_code: str) -> None: ...

    async def extend_lease(self, lease: JobLease, visibility_timeout: float) -> bool: ...

    async def publish_event(self, run_id: str, event_json: str) -> str: ...

    def subscribe_events(self, run_id: str, after_id: str | None = None) -> AsyncIterator[tuple[str, str]]: ...

    async def depth(self, queue: str) -> int: ...

    async def heartbeat(self, consumer_id: str, queues: tuple[str, ...]) -> None: ...

    async def recover_stale(self, consumer_id: str, visibility_timeout: float) -> int: ...


def make_job(
    queue: str,
    kind: str,
    *,
    owner_id: str,
    project_id: str | None,
    payload: dict,
    idempotency_key: str,
) -> Job:
    return Job(
        id=f"job-{uuid.uuid4().hex[:12]}",
        queue=queue,
        kind=kind,
        owner_id=owner_id,
        project_id=project_id,
        payload={"kind": kind, **payload},
        idempotency_key=idempotency_key,
    )


class InMemoryJobQueue:
    """In-process queue for offline dev and unit tests; supports event pub/sub."""

    def __init__(self, jobs: WorkerJobRepository | None = None) -> None:
        self.jobs = jobs or MemoryWorkerJobRepository()
        self._queues: dict[str, asyncio.Queue[str]] = {}
        self._events: dict[str, list[tuple[str, str]]] = {}
        self._subscribers: dict[str, list[asyncio.Queue[tuple[str, str]]]] = {}
        self._event_seq = 0
        self._lock = asyncio.Lock()

    def _queue_for(self, name: str) -> asyncio.Queue[str]:
        return self._queues.setdefault(name, asyncio.Queue())

    async def enqueue(self, job: Job) -> str:
        record = WorkerJobRecord(
            id=job.id, queue=job.queue, owner_id=job.owner_id, project_id=job.project_id,
            payload=job.payload, idempotency_key=job.idempotency_key,
        )
        if not await self.jobs.create(record):
            existing = await self.jobs.by_idempotency_key(job.idempotency_key)
            return existing.id if existing else job.id
        await self._queue_for(job.queue).put(job.id)
        return job.id

    async def claim(self, queue: str, consumer_id: str, visibility_timeout: float) -> JobLease | None:
        try:
            job_id = await asyncio.wait_for(self._queue_for(queue).get(), timeout=0.2)
        except asyncio.TimeoutError:
            return None
        record = await self.jobs.claim(job_id, consumer_id, visibility_timeout)
        if record is None:
            return None
        return JobLease(
            job=Job(
                id=record.id, queue=record.queue, kind=record.payload.get("kind", "research_run"),
                owner_id=record.owner_id, project_id=record.project_id,
                payload=record.payload, idempotency_key=record.idempotency_key,
            ),
            lease_token=f"{consumer_id}:{record.attempts}",
            consumer_id=consumer_id,
            attempts=record.attempts,
        )

    async def ack(self, lease: JobLease) -> None:
        await self.jobs.finish(lease.job.id, "succeeded")

    async def fail(self, lease: JobLease, error_code: str) -> None:
        await self.jobs.finish(lease.job.id, "failed", error_code)

    async def extend_lease(self, lease: JobLease, visibility_timeout: float) -> bool:
        return await self.jobs.heartbeat(lease.job.id, lease.consumer_id, visibility_timeout)

    async def publish_event(self, run_id: str, event_json: str) -> str:
        async with self._lock:
            self._event_seq += 1
            event_id = f"mem-{self._event_seq}"
            self._events.setdefault(run_id, []).append((event_id, event_json))
            subscribers = list(self._subscribers.get(run_id, []))
        for queue in subscribers:
            queue.put_nowait((event_id, event_json))
        return event_id

    async def subscribe_events(self, run_id: str, after_id: str | None = None) -> AsyncIterator[tuple[str, str]]:
        queue: asyncio.Queue[tuple[str, str]] = asyncio.Queue()
        async with self._lock:
            existing = list(self._events.get(run_id, []))
            self._subscribers.setdefault(run_id, []).append(queue)
        try:
            start = 0
            if after_id:
                for index, (event_id, _) in enumerate(existing):
                    if event_id == after_id:
                        start = index + 1
                        break
            for event_id, payload in existing[start:]:
                yield event_id, payload
            while True:
                yield await queue.get()
        finally:
            async with self._lock:
                self._subscribers[run_id] = [q for q in self._subscribers.get(run_id, []) if q is not queue]

    async def depth(self, queue: str) -> int:
        return self._queue_for(queue).qsize()

    async def heartbeat(self, consumer_id: str, queues: tuple[str, ...]) -> None:
        return None

    async def recover_stale(self, consumer_id: str, visibility_timeout: float) -> int:
        expired = await self.jobs.expired_leases()
        for record in expired:
            await self.jobs.finish(record.id, "retrying")
            await self._queue_for(record.queue).put(record.id)
        return len(expired)


class RedisStreamJobQueue:
    """Durable Redis Streams queue with consumer groups, leases and event fan-out."""

    def __init__(
        self,
        redis_client,
        jobs: WorkerJobRepository | None = None,
        *,
        group: str = "tracer-workers",
        event_ttl_seconds: int = 86400,
    ) -> None:
        self.redis = redis_client
        self.jobs = jobs or SqlWorkerJobRepository("sqlite:///./worker_jobs.db")
        self.group = group
        self.event_ttl_seconds = event_ttl_seconds

    @staticmethod
    def _decode(payload: dict | bytes | str) -> dict:
        if isinstance(payload, dict):
            raw = payload.get("payload") or payload.get("job")
        else:
            raw = payload
        if isinstance(raw, bytes):
            raw = raw.decode()
        if isinstance(raw, str):
            return json.loads(raw)
        return dict(raw or {})

    async def _ensure_group(self, queue: str) -> None:
        try:
            await self.redis.xgroup_create(f"stream:{queue}", self.group, id="0", mkstream=True)
        except Exception as error:  # BUSYGROUP on existing group
            if "BUSYGROUP" not in str(error):
                raise

    async def enqueue(self, job: Job) -> str:
        record = WorkerJobRecord(
            id=job.id, queue=job.queue, owner_id=job.owner_id, project_id=job.project_id,
            payload=job.payload, idempotency_key=job.idempotency_key,
        )
        if not await self.jobs.create(record):
            existing = await self.jobs.by_idempotency_key(job.idempotency_key)
            return existing.id if existing else job.id
        await self._ensure_group(job.queue)
        await self.redis.xadd(
            f"stream:{job.queue}",
            {"job_id": job.id, "payload": json.dumps(job.payload)},
        )
        return job.id

    async def claim(self, queue: str, consumer_id: str, visibility_timeout: float) -> JobLease | None:
        await self._ensure_group(queue)
        for _ in range(5):
            response = await self.redis.xreadgroup(
                self.group, consumer_id, {f"stream:{queue}": ">"}, count=1, block=500
            )
            if not response:
                return None
            _stream, entries = response[0]
            for message_id, fields in entries:
                data = self._decode(fields)
                job_id = data.get("id") or fields.get("job_id")
                if not job_id:
                    await self.redis.xack(f"stream:{queue}", self.group, message_id)
                    continue
                record = await self.jobs.claim(job_id, consumer_id, visibility_timeout)
                if record is None:
                    await self.redis.xack(f"stream:{queue}", self.group, message_id)
                    continue
                return JobLease(
                    job=Job(
                        id=record.id, queue=record.queue,
                        kind=record.payload.get("kind", "research_run"),
                        owner_id=record.owner_id, project_id=record.project_id,
                        payload=record.payload, idempotency_key=record.idempotency_key,
                    ),
                    lease_token=message_id,
                    consumer_id=consumer_id,
                    attempts=record.attempts,
                )
        return None

    async def ack(self, lease: JobLease) -> None:
        await self.redis.xack(f"stream:{lease.job.queue}", self.group, lease.lease_token)
        await self.jobs.finish(lease.job.id, "succeeded")

    async def fail(self, lease: JobLease, error_code: str) -> None:
        await self.redis.xack(f"stream:{lease.job.queue}", self.group, lease.lease_token)
        await self.redis.xadd(
            f"dlq:{lease.job.queue}",
            {"job_id": lease.job.id, "error_code": error_code, "payload": json.dumps(lease.job.payload)},
        )
        await self.jobs.finish(lease.job.id, "failed", error_code)

    async def extend_lease(self, lease: JobLease, visibility_timeout: float) -> bool:
        return await self.jobs.heartbeat(lease.job.id, lease.consumer_id, visibility_timeout)

    async def publish_event(self, run_id: str, event_json: str) -> str:
        key = f"events:{run_id}"
        message_id = await self.redis.xadd(key, {"data": event_json})
        await self.redis.expire(key, self.event_ttl_seconds)
        return message_id

    async def subscribe_events(self, run_id: str, after_id: str | None = None) -> AsyncIterator[tuple[str, str]]:
        last_id = after_id or "0-0"
        while True:
            response = await self.redis.xread({f"events:{run_id}": last_id}, count=50, block=500)
            if not response:
                continue
            _stream, entries = response[0]
            for message_id, fields in entries:
                last_id = message_id
                raw = fields.get("data") if isinstance(fields, dict) else None
                if isinstance(raw, bytes):
                    raw = raw.decode()
                yield message_id, str(raw or "")

    async def depth(self, queue: str) -> int:
        return int(await self.redis.xlen(f"stream:{queue}"))

    async def heartbeat(self, consumer_id: str, queues: tuple[str, ...]) -> None:
        await self.redis.set(
            f"worker:{consumer_id}",
            datetime.now(timezone.utc).isoformat(),
            ex=30,
        )

    async def recover_stale(self, consumer_id: str, visibility_timeout: float) -> int:
        expired = await self.jobs.expired_leases()
        for record in expired:
            await self.jobs.finish(record.id, "retrying")
            await self._ensure_group(record.queue)
            await self.redis.xadd(
                f"stream:{record.queue}",
                {"job_id": record.id, "payload": json.dumps(record.payload)},
            )
        return len(expired)


def build_job_queue(settings: Settings):
    jobs = (
        SqlWorkerJobRepository(settings.database_url)
        if settings.database_url and settings.database_url != "memory"
        else MemoryWorkerJobRepository()
    )
    if settings.worker_mode == "redis":
        import redis.asyncio as aioredis

        return RedisStreamJobQueue(aioredis.from_url(settings.redis_url, decode_responses=True), jobs)
    return InMemoryJobQueue(jobs)


__all__ = [
    "InMemoryJobQueue",
    "Job",
    "JobLease",
    "JobQueue",
    "RedisStreamJobQueue",
    "build_job_queue",
    "make_job",
]
