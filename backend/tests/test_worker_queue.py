"""Durable queue, worker loop, lease recovery and Redis SSE fan-out tests."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.config import Settings
from app.main import create_app
from app.providers.offline import StaticFixtureSourceProvider, fixture_source
from app.workers.jobs import MemoryWorkerJobRepository, WorkerJobRecord
from app.workers.queue import InMemoryJobQueue, RedisStreamJobQueue, make_job
from app.workers.worker import WorkerLoop


@pytest.mark.asyncio
async def test_in_memory_queue_ack_idempotency_and_recovery() -> None:
    queue = InMemoryJobQueue()
    job = make_job(
        "research", "research_run", owner_id="user-1", project_id="proj-1",
        payload={"run_id": "run-1"}, idempotency_key="research:run-1:1",
    )
    assert await queue.enqueue(job) == job.id
    assert await queue.enqueue(job) == job.id  # idempotent
    assert await queue.depth("research") == 1

    lease = await queue.claim("research", "worker-1", visibility_timeout=120)
    assert lease is not None and lease.job.id == job.id and lease.attempts == 1
    assert await queue.claim("research", "worker-2", visibility_timeout=120) is None
    assert await queue.extend_lease(lease, 120) is True
    await queue.ack(lease)
    record = await queue.jobs.get(job.id)
    assert record is not None and record.status == "succeeded" and record.lease_owner is None

    failing = make_job(
        "research", "research_run", owner_id="user-1", project_id="proj-1",
        payload={"run_id": "run-2"}, idempotency_key="research:run-2:1",
    )
    await queue.enqueue(failing)
    lease2 = await queue.claim("research", "worker-1", visibility_timeout=120)
    assert lease2 is not None
    await queue.fail(lease2, "worker_valueerror")
    record2 = await queue.jobs.get(failing.id)
    assert record2 is not None and record2.status == "failed" and record2.error_code == "worker_valueerror"


@pytest.mark.asyncio
async def test_stale_lease_recovery_requeues_expired_job() -> None:
    jobs = MemoryWorkerJobRepository()
    record = WorkerJobRecord(
        id="job-expired", queue="research", owner_id="user-1", project_id="proj-1",
        payload={"run_id": "run-1"}, idempotency_key="research:run-1:1",
    )
    await jobs.create(record)
    claimed = await jobs.claim("job-expired", "dead-worker", 0.01)
    assert claimed is not None
    # Force the lease into the past to simulate a crashed worker.
    claimed.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    queue = InMemoryJobQueue(jobs)
    await asyncio.sleep(0.02)
    assert await queue.recover_stale("worker-2", 120) == 1
    lease = await queue.claim("research", "worker-2", 120)
    assert lease is not None and lease.job.id == "job-expired" and lease.attempts == 2


@pytest.mark.asyncio
async def test_worker_loop_dispatches_and_acks_or_fails() -> None:
    queue = InMemoryJobQueue()
    handled: list[str] = []

    class Orchestrator:
        async def run(self, run_id, owner_id, *, project_id=None):
            handled.append(f"research:{run_id}:{owner_id}:{project_id}")

    class ExecutionManager:
        async def execute(self, execution_id, project_id, owner_id):
            handled.append(f"agent:{execution_id}:{project_id}:{owner_id}")
            if execution_id == "bad":
                raise RuntimeError("sandbox failed")

    loop = WorkerLoop(
        queue,
        research_orchestrator=Orchestrator(),
        agent_execution_manager=ExecutionManager(),
        consumer_id="worker-test",
    )
    job_a = make_job(
        "research", "research_run", owner_id="u1", project_id="p1",
        payload={"run_id": "r1", "project_id": "p1"}, idempotency_key="research:r1:1",
    )
    job_b = make_job(
        "agent_exec", "agent_execution", owner_id="u1", project_id="p1",
        payload={"execution_id": "bad", "project_id": "p1"}, idempotency_key="agent_exec:bad",
    )
    await queue.enqueue(job_a)
    await queue.enqueue(job_b)
    assert await loop.process_once() is True
    assert await loop.process_once() is True
    assert handled == ["research:r1:u1:p1", "agent:bad:p1:u1"]
    records = [await queue.jobs.get(job_a.id), await queue.jobs.get(job_b.id)]
    assert records[0] is not None and records[0].status == "succeeded"
    assert records[1] is not None and records[1].status == "failed"


@pytest.mark.asyncio
async def test_redis_stream_queue_api_and_event_fanout() -> None:
    class FakeRedis:
        def __init__(self) -> None:
            self.streams: dict[str, list[tuple[str, dict]]] = {}
            self.seq = 0
            self.acked: list[tuple[str, str]] = []

        async def xgroup_create(self, name, group, id="0", mkstream=False):
            self.streams.setdefault(name, [])
            return 0

        async def xadd(self, name, fields):
            self.seq += 1
            message_id = f"{self.seq}-0"
            self.streams.setdefault(name, []).append((message_id, fields))
            return message_id

        async def xreadgroup(self, group, consumer, streams, count=1, block=500):
            name = next(iter(streams))
            entries = self.streams.get(name, [])
            if not entries:
                return []
            return [(name, [entries[-1]])]

        async def xack(self, name, group, message_id):
            self.acked.append((name, message_id))
            return 1

        async def xlen(self, name):
            return len(self.streams.get(name, []))

        async def expire(self, name, ttl):
            return True

        async def set(self, name, value, ex=None):
            return True

        async def xread(self, streams, count=50, block=500):
            name, last_id = next(iter(streams.items()))
            entries = self.streams.get(name, [])
            start = int(last_id.split("-")[0]) if "-" in last_id else 0
            fresh = [(mid, fields) for mid, fields in entries if int(mid.split("-")[0]) > start]
            return [(name, fresh)] if fresh else []

    fake = FakeRedis()
    queue = RedisStreamJobQueue(fake, MemoryWorkerJobRepository())
    job = make_job(
        "research", "research_run", owner_id="u1", project_id="p1",
        payload={"run_id": "run-1"}, idempotency_key="research:run-1:1",
    )
    await queue.enqueue(job)
    assert await queue.depth("research") == 1
    lease = await queue.claim("research", "consumer-1", 60)
    assert lease is not None and lease.job.id == job.id
    await queue.ack(lease)
    assert fake.acked
    await queue.publish_event("run-1", json.dumps({"type": "changed"}))
    gen = queue.subscribe_events("run-1")
    event_id, payload = await anext(gen)
    assert json.loads(payload) == {"type": "changed"} and event_id.endswith("-0")
    await gen.aclose()
    await queue.heartbeat("consumer-1", ("research",))


def test_http_redis_mode_enqueues_worker_and_sse_notifications(tmp_path, monkeypatch) -> None:
    shared_queue = InMemoryJobQueue()
    monkeypatch.setattr(main_module, "build_job_queue", lambda _settings: shared_queue)
    from app.security.rate_limit import MemoryRateLimiter
    monkeypatch.setattr(main_module, "build_rate_limiter", lambda _settings: MemoryRateLimiter())
    settings = Settings.from_env({
        "DATABASE_URL": f"sqlite:///{tmp_path}/worker_http.db",
        "AUTH_SECRET": "integration-test-secret-integration-test-secret",
        "WORKER_MODE": "redis",
    })
    source = fixture_source("Commerce review", "The local market grew 18% in 2025 in India.", "Institute")
    client = TestClient(create_app(settings=settings, source_provider=StaticFixtureSourceProvider([source])))
    token = client.post(
        "/auth/register", json={"email": "founder@example.com", "password": "password123"}
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    project = client.post("/projects", json={
        "name": "WorkerProject",
        "productProfile": {
            "productName": "WorkerProject",
            "productDescription": "A product for testing durable workers.",
            "targetCustomer": "Small retailers",
            "region": "India",
            "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
        },
    }, headers=headers).json()
    draft = client.post(f"/projects/{project['id']}/research", json={}, headers=headers).json()
    assert client.post(f"/projects/{project['id']}/research/{draft['id']}/confirm", headers=headers).status_code == 202
    # In Redis mode the API only enqueues; no inline BackgroundTasks execution.
    before = client.get(f"/projects/{project['id']}/research/{draft['id']}", headers=headers).json()
    assert before["status"] == "queued"
    assert shared_queue.jobs.by_idempotency_key is not None

    async def process_job():
        loop = WorkerLoop(
            shared_queue,
            research_orchestrator=client.app.state.research_service.orchestrator,
            agent_execution_manager=client.app.state.agent_execution_manager,
        )
        return await loop.process_once()

    assert asyncio.run(process_job()) is True
    after = client.get(f"/projects/{project['id']}/research/{draft['id']}", headers=headers).json()
    assert after["status"] in {"completed", "partial"} and after["reportAvailable"] is True
    with client.stream(
        "GET", f"/projects/{project['id']}/research/{draft['id']}/events/stream", headers=headers
    ) as stream:
        frames = "".join(stream.iter_text())
    assert "event: done" in frames
    client.close()


def test_legacy_runs_routes_use_dispatcher_in_redis_mode(tmp_path, monkeypatch) -> None:
    shared_queue = InMemoryJobQueue()
    monkeypatch.setattr(main_module, "build_job_queue", lambda _settings: shared_queue)
    from app.security.rate_limit import MemoryRateLimiter
    monkeypatch.setattr(main_module, "build_rate_limiter", lambda _settings: MemoryRateLimiter())
    settings = Settings.from_env({
        "DATABASE_URL": f"sqlite:///{tmp_path}/legacy_worker.db",
        "AUTH_SECRET": "integration-test-secret-integration-test-secret",
        "WORKER_MODE": "redis",
    })
    source = fixture_source("Legacy brief", "India retail grew 14% in 2025.", "Agency")
    client = TestClient(create_app(settings=settings, source_provider=StaticFixtureSourceProvider([source])))
    token = client.post(
        "/auth/register", json={"email": "legacy@example.com", "password": "password123"}
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post("/runs", json={
        "productName": "Legacy",
        "productDescription": "A product confirming legacy route dispatches via worker queue.",
        "targetCustomer": "Retailers",
        "region": "India",
        "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
    }, headers=headers).json()
    confirm = client.post(
        f"/runs/{created['id']}/market-definition",
        json={"category": "Retail", "includedBoundaries": "India retail"},
        headers=headers,
    )
    assert confirm.status_code == 202
    assert client.get(f"/runs/{created['id']}", headers=headers).json()["status"] == "queued"

    async def process_job():
        loop = WorkerLoop(
            shared_queue,
            research_orchestrator=client.app.state.research_service.orchestrator,
            agent_execution_manager=client.app.state.agent_execution_manager,
        )
        return await loop.process_once()

    assert asyncio.run(process_job()) is True
    done = client.get(f"/runs/{created['id']}", headers=headers).json()
    assert done["status"] in {"completed", "partial"}
    client.close()
