"""Rate limiting unit and HTTP integration tests."""

from __future__ import annotations

import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.security.rate_limit import (
    MemoryRateLimiter,
    RateLimitExceeded,
    RateLimitService,
    RedisRateLimiter,
    bucket_for_path,
)


@pytest.mark.asyncio
async def test_memory_sliding_window_and_key_isolation() -> None:
    limiter = MemoryRateLimiter()
    for _ in range(2):
        decision = await limiter.check("user:1", limit=2, window_seconds=0.15)
        assert decision.allowed is True
    blocked = await limiter.check("user:1", limit=2, window_seconds=0.15)
    assert blocked.allowed is False and blocked.remaining == 0
    assert (await limiter.check("user:2", limit=2, window_seconds=0.15)).allowed is True
    await asyncio.sleep(0.16)
    assert (await limiter.check("user:1", limit=2, window_seconds=0.15)).allowed is True


@pytest.mark.asyncio
async def test_redis_rate_limiter_decision_contract() -> None:
    class FakeRedis:
        def __init__(self) -> None:
            self.hits: dict[str, int] = {}

        async def eval(self, script, numkeys, key, now, window, limit, member):
            self.hits[key] = self.hits.get(key, 0) + 1
            count = self.hits[key]
            if count > limit:
                return (0, limit, 0, now + window)
            return (1, limit, limit - count, now + window)

    fake = FakeRedis()
    limiter = RedisRateLimiter(fake)
    first = await limiter.check("chat:user:1", limit=1, window_seconds=60)
    second = await limiter.check("chat:user:1", limit=1, window_seconds=60)
    assert first.allowed is True and first.remaining == 0
    assert second.allowed is False and second.limit == 1
    assert "ZREMRANGEBYSCORE" in fake.hits or len(fake.hits) == 1


def test_bucket_selection_is_most_specific() -> None:
    assert bucket_for_path("/auth/login", "POST") == "auth"
    assert bucket_for_path("/projects/p1/conversations/c1/messages", "POST") == "chat"
    assert bucket_for_path("/projects/p1/dashboard/edits", "POST") == "dashboard"
    assert bucket_for_path("/projects/p1/agents/pricing_scout/execute", "POST") == "agent_exec"
    assert bucket_for_path("/runs", "POST") == "runs"
    assert bucket_for_path("/projects/p1/research/run1/confirm", "POST") == "runs"
    assert bucket_for_path("/projects", "GET") == "api"


@pytest.mark.asyncio
async def test_rate_limit_service_enforces_and_reports_exceeded() -> None:
    settings = Settings.from_env({"RATE_LIMIT_API_PER_MINUTE": "1"})
    service = RateLimitService(MemoryRateLimiter(), settings)
    first = await service.enforce("/projects", "GET", user_id="user-1")
    assert first is not None and first.allowed is True
    with pytest.raises(RateLimitExceeded) as error:
        await service.enforce("/projects", "GET", user_id="user-1")
    assert error.value.bucket == "api"
    # Different user and different bucket are unaffected.
    assert await service.enforce("/projects", "GET", user_id="user-2")
    assert await service.enforce("/auth/login", "POST", ip_address="203.0.113.7")


def make_client(database_url: str, **env: str) -> TestClient:
    values = {
        "DATABASE_URL": database_url,
        "AUTH_SECRET": "integration-test-secret-integration-test-secret",
        "AUTH_TOKEN_HOURS": "24",
    }
    values.update(env)
    return TestClient(create_app(settings=Settings.from_env(values)))


def test_http_rate_limits_headers_429_audit_and_isolation(tmp_path) -> None:
    client = make_client(
        f"sqlite:///{tmp_path}/rate.db",
        RATE_LIMIT_API_PER_MINUTE="2",
        RATE_LIMIT_LOGIN_PER_MINUTE="4",
    )
    registered = client.post(
        "/auth/register", json={"email": "founder@example.com", "password": "password123"}
    )
    assert registered.status_code == 201
    headers = {"Authorization": f"Bearer {registered.json()['token']}"}

    assert client.get("/projects", headers=headers).status_code == 200
    second = client.get("/projects", headers=headers)
    assert second.status_code == 200
    assert second.headers["X-RateLimit-Limit"] == "2"
    assert second.headers["X-RateLimit-Remaining"] == "0"
    blocked = client.get("/projects", headers=headers)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limit_exceeded"
    assert blocked.headers["Retry-After"].isdigit()
    assert blocked.headers["X-RateLimit-Remaining"] == "0"

    # Health endpoints are exempt, and a second user has an independent window.
    assert client.get("/healthz").status_code == 200
    other = client.post("/auth/register", json={"email": "other@example.com", "password": "password123"})
    assert other.status_code == 201
    assert client.get("/projects", headers={"Authorization": f"Bearer {other.json()['token']}"}).status_code == 200

    # Auth IP bucket is independent from user API buckets and returns 429 on exceed.
    assert client.post("/auth/login", json={"email": "founder@example.com", "password": "password123"}).status_code == 200
    assert client.post("/auth/login", json={"email": "founder@example.com", "password": "wrong"}).status_code == 401
    third = client.post("/auth/login", json={"email": "founder@example.com", "password": "wrong"})
    assert third.status_code == 429

    import asyncio
    from app.audit.repository import AuditQuery
    from app.audit.service import AuditService
    from app.audit.repository import SqlAuditRepository

    events = asyncio.run(AuditService(SqlAuditRepository(
        f"sqlite:///{tmp_path}/rate.db"
    )).list(AuditQuery(action="security.rate_limited")))
    assert len(events) >= 2
    client.close()
