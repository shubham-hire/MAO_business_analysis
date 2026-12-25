"""Metrics, redacted JSON logs, readiness and stage telemetry tests."""

from __future__ import annotations

import json
import logging

import sqlalchemy as sa
from fastapi.testclient import TestClient

import app.main as main_module
from app.config import Settings
from app.infrastructure.metadata import run_metrics_table
from app.main import create_app
from app.observability.logging import RedactingJSONFormatter
from app.observability.metrics import MetricsRegistry


def test_metrics_registry_renders_prometheus_text() -> None:
    registry = MetricsRegistry()
    registry.inc("runs_total", status="completed")
    registry.inc("runs_total", status="completed")
    registry.gauge("queue_depth", 3.0, queue="research")
    registry.observe("run_duration_seconds", 1.25, stage="market_statistics")
    text = registry.render()
    assert "runs_total{status=\"completed\"} 2" in text
    assert "queue_depth{queue=\"research\"} 3" in text
    assert "run_duration_seconds_count{stage=\"market_statistics\"} 1" in text
    assert "run_duration_seconds_sum{stage=\"market_statistics\"} 1.25" in text


def test_json_formatter_redacts_secrets() -> None:
    formatter = RedactingJSONFormatter()
    record = logging.LogRecord(
        name="app.test", level=logging.INFO, pathname=__file__, lineno=1,
        msg="Login with api_key=%s", args=("sk-secret-value",), exc_info=None,
    )
    record.context = {"authorization": "Bearer abc", "email": "founder@example.com"}
    parsed = json.loads(formatter.format(record))
    assert "sk-secret-value" not in parsed["message"]
    assert parsed["context"]["authorization"] == "[REDACTED]"
    assert parsed["context"]["email"] == "founder@example.com"


def make_client(database_url: str, **env: str) -> TestClient:
    values = {
        "DATABASE_URL": database_url,
        "AUTH_SECRET": "integration-test-secret-integration-test-secret",
        "AUTH_TOKEN_HOURS": "24",
        "ADMIN_EMAILS": "admin@example.com",
    }
    values.update(env)
    return TestClient(create_app(settings=Settings.from_env(values)))


def test_readiness_metrics_admin_gate_and_stage_telemetry(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path}/ops.db"
    client = make_client(database_url)
    assert client.get("/healthz").json() == {"status": "ok"}
    ready = client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json()["checks"]["database"] == "ok"

    user = client.post(
        "/auth/register", json={"email": "founder@example.com", "password": "password123"}
    ).json()
    assert client.get("/metrics", headers={"Authorization": f"Bearer {user['token']}"}).status_code == 403
    admin = client.post(
        "/auth/register", json={"email": "admin@example.com", "password": "password123"}
    ).json()
    metrics_response = client.get("/metrics", headers={"Authorization": f"Bearer {admin['token']}"})
    assert metrics_response.status_code == 200
    assert "audit_events_total" in metrics_response.text
    assert "runs_total" in metrics_response.text

    headers = {"Authorization": f"Bearer {user['token']}"}
    project = client.post("/projects", json={
        "name": "Telemetry",
        "productProfile": {
            "productName": "Telemetry",
            "productDescription": "A product used to test stage metrics.",
            "targetCustomer": "Small retailers",
            "region": "India",
            "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
        },
    }, headers=headers).json()
    draft = client.post(f"/projects/{project['id']}/research", json={}, headers=headers).json()
    client.post(f"/projects/{project['id']}/research/{draft['id']}/confirm", headers=headers)
    client.close()

    engine = sa.create_engine(database_url)
    with engine.connect() as connection:
        rows = connection.execute(
            sa.select(run_metrics_table).where(run_metrics_table.c.run_id == draft["id"])
        ).all()
    assert len(rows) == 7
    assert all(row.cost_basis == "not_measured" and row.estimated_cost_inr is None for row in rows)
    assert all(row.duration_ms >= 0 for row in rows)
    engine.dispose()


def test_readyz_degrades_when_redis_unavailable(tmp_path, monkeypatch) -> None:
    class BrokenQueue:
        redis = None

    monkeypatch.setattr(main_module, "build_job_queue", lambda _settings: BrokenQueue())
    from app.security.rate_limit import MemoryRateLimiter
    monkeypatch.setattr(main_module, "build_rate_limiter", lambda _settings: MemoryRateLimiter())
    client = make_client(
        f"sqlite:///{tmp_path}/degraded.db",
        WORKER_MODE="redis",
        REDIS_URL="redis://localhost:6379/0",
    )
    ready = client.get("/readyz")
    assert ready.status_code == 503
    assert ready.json()["checks"]["redis"] == "unavailable"
    assert client.get("/healthz").status_code == 200
    client.close()
