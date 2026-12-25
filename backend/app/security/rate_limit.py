"""Sliding-window rate limiting with atomic Redis and in-memory backends."""

from __future__ import annotations

import asyncio
import hashlib
import time
from collections import deque
from dataclasses import dataclass
from typing import Protocol

from app.config import Settings

_REDIS_SLIDING_WINDOW = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]
redis.call('ZREMRANGEBYSCORE', key, 0, now - window)
local count = redis.call('ZCARD', key)
if count >= limit then
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local reset = now + window
    if oldest[2] then reset = tonumber(oldest[2]) + window end
    return {0, limit, 0, reset}
end
redis.call('ZADD', key, now, member)
redis.call('PEXPIRE', key, math.ceil(window * 2))
return {1, limit, limit - count - 1, now + window}
"""


class RateLimitExceeded(Exception):
    def __init__(self, decision: "RateLimitDecision", bucket: str) -> None:
        self.decision = decision
        self.bucket = bucket
        super().__init__(f"Rate limit exceeded for {bucket}. Try again later.")


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    reset_at: float


class RateLimiter(Protocol):
    async def check(self, key: str, *, limit: int, window_seconds: float) -> RateLimitDecision: ...


class MemoryRateLimiter:
    """Per-process sliding window for offline dev and test suites."""

    def __init__(self) -> None:
        self._windows: dict[str, deque[float]] = {}
        self._lock = asyncio.Lock()

    async def check(self, key: str, *, limit: int, window_seconds: float) -> RateLimitDecision:
        async with self._lock:
            now = time.monotonic()
            cutoff = now - window_seconds
            window = self._windows.setdefault(key, deque())
            while window and window[0] <= cutoff:
                window.popleft()
            if len(window) >= limit:
                reset_at = now + max(0.0, window[0] + window_seconds - now) if window else now + window_seconds
                return RateLimitDecision(False, limit, 0, reset_at)
            window.append(now)
            return RateLimitDecision(True, limit, limit - len(window), now + window_seconds)


class RedisRateLimiter:
    """Atomic sliding window shared across API replicas."""

    def __init__(self, redis_client) -> None:
        self._client = redis_client

    async def check(self, key: str, *, limit: int, window_seconds: float) -> RateLimitDecision:
        now_ms = int(time.time() * 1000)
        window_ms = int(window_seconds * 1000)
        member = f"{now_ms}-{hashlib.sha256(key.encode()).hexdigest()[:8]}"
        allowed, limit_value, remaining, reset_ms = await self._client.eval(
            _REDIS_SLIDING_WINDOW, 1, f"rl:{key}", now_ms, window_ms, limit, member
        )
        return RateLimitDecision(
            allowed=bool(allowed),
            limit=int(limit_value),
            remaining=max(0, int(remaining)),
            reset_at=float(reset_ms) / 1000.0,
        )


def build_rate_limiter(settings: Settings):
    if settings.redis_url and settings.worker_mode == "redis":
        import redis.asyncio as aioredis

        return RedisRateLimiter(aioredis.from_url(settings.redis_url, decode_responses=True))
    return MemoryRateLimiter()


@dataclass(frozen=True)
class RateBucket:
    name: str
    limit: int
    window_seconds: float


def buckets_for_settings(settings: Settings) -> dict[str, RateBucket]:
    return {
        "api": RateBucket("api", settings.rate_limit_api_per_minute, 60),
        "chat": RateBucket("chat", settings.rate_limit_chat_per_minute, 60),
        "dashboard": RateBucket("dashboard", settings.rate_limit_dashboard_edits_per_minute, 60),
        "runs": RateBucket("runs", settings.rate_limit_runs_per_hour, 3600),
        "agent_exec": RateBucket("agent_exec", settings.rate_limit_agent_executions_per_hour, 3600),
        "auth": RateBucket("auth", settings.rate_limit_login_per_minute, 60),
    }


def bucket_for_path(path: str, method: str) -> RateBucket | None:
    """Return the most specific rate bucket for a request path."""
    if path in {"/auth/login", "/auth/register"} and method == "POST":
        return "auth"
    if path.endswith("/dashboard/edits") or path.endswith("/dashboard/rollback"):
        return "dashboard"
    if path.endswith("/execute") and "/agents/" in path:
        return "agent_exec"
    if path.endswith("/messages") and method == "POST":
        return "chat"
    if (
        path == "/runs" and method == "POST"
        or path.endswith("/confirm") and "/research/" in path
        or path.endswith("/retry") and ("/research/" in path or path.startswith("/runs/"))
        or path.endswith("/market-definition") and method == "POST"
    ):
        return "runs"
    return "api"


class RateLimitService:
    def __init__(self, limiter: RateLimiter, settings: Settings) -> None:
        self.limiter = limiter
        self.settings = settings
        self.buckets = buckets_for_settings(settings)

    async def enforce(
        self,
        path: str,
        method: str,
        *,
        user_id: str | None = None,
        ip_address: str | None = None,
        multiplier: float = 1.0,
    ) -> RateLimitDecision | None:
        bucket_name = bucket_for_path(path, method)
        if bucket_name is None:
            return None
        bucket = self.buckets[bucket_name]
        subject = f"user:{user_id}" if user_id else f"ip:{ip_address or 'unknown'}"
        key = f"{bucket.name}:{subject}"
        limit = max(1, int(bucket.limit * max(0.1, multiplier)))
        decision = await self.limiter.check(key, limit=limit, window_seconds=bucket.window_seconds)
        if not decision.allowed:
            raise RateLimitExceeded(decision, bucket.name)
        return decision


__all__ = [
    "MemoryRateLimiter",
    "RateBucket",
    "RateLimitDecision",
    "RateLimitExceeded",
    "RateLimitService",
    "RateLimiter",
    "RedisRateLimiter",
    "build_rate_limiter",
]
