"""Unit and integration tests for append-only redacted audit logging."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.audit.repository import AuditQuery, MemoryAuditRepository, SqlAuditRepository
from app.audit.schemas import AuditOutcome, redact
from app.audit.service import AuditService
from app.config import Settings
from app.main import create_app


def test_redaction_scrubs_secrets_and_bounds_payloads() -> None:
    payload = {
        "email": "founder@example.com",
        "api_key": "sk-live-secret-123",
        "nested": {"Authorization": "Bearer abc", "token": "jwt-value", "safe": "ok"},
        "items": [f"value-{index}" for index in range(40)],
        "long": "x" * 900,
    }
    cleaned = redact(payload)
    assert cleaned["api_key"] == "[REDACTED]"
    assert cleaned["nested"]["Authorization"] == "[REDACTED]"
    assert cleaned["nested"]["token"] == "[REDACTED]"
    assert cleaned["nested"]["safe"] == "ok"
    assert len(cleaned["items"]) == 25
    assert cleaned["long"].endswith("…")
    assert "sk-live-secret-123" not in str(cleaned)
    assert "Bearer abc" not in str(cleaned)


@pytest.mark.asyncio
async def test_audit_service_filters_and_sql_persistence(tmp_path) -> None:
    db_url = f"sqlite:///{tmp_path}/audit.db"
    service = AuditService(SqlAuditRepository(db_url), hash_salt="test-salt")
    first = await service.record(
        "run.created", actor_user_id="user-1", target_type="run", target_id="run-1",
        project_id="proj-1", details={"api_key": "never-store", "objective": "Research pricing"},
        ip_address="203.0.113.10",
    )
    await service.record(
        "auth.login_failed", actor_user_id="user-2", target_type="user",
        outcome=AuditOutcome.FAILURE, details={"password": "hunter2"},
    )
    assert first.ip_hash and first.ip_hash != "203.0.113.10"
    assert AuditService(SqlAuditRepository(db_url), hash_salt="test-salt").hash_ip("203.0.113.10") == first.ip_hash

    project_events = await service.list(AuditQuery(project_id="proj-1"))
    assert [item.action for item in project_events] == ["run.created"]
    assert "never-store" not in str(project_events[0].details)
    assert project_events[0].details["objective"] == "Research pricing"
    assert [item.action for item in await service.list(AuditQuery(outcome="failure"))] == ["auth.login_failed"]

    memory = AuditService(MemoryAuditRepository())
    await memory.record("dashboard.edited", actor_user_id="u", target_type="dashboard", target_id="d1")
    assert len(await memory.list(AuditQuery(action="dashboard.edited", actor_user_id="u"))) == 1
    assert not hasattr(memory.repository, "delete") and not hasattr(memory.repository, "update")


def make_client(database_url: str) -> TestClient:
    settings = Settings.from_env({
        "DATABASE_URL": database_url,
        "AUTH_SECRET": "integration-test-secret-integration-test-secret",
        "AUTH_TOKEN_HOURS": "24",
    })
    return TestClient(create_app(settings=settings))


def test_http_actions_emit_redacted_audit_events(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path}/audit_http.db"
    client = make_client(database_url)
    registered = client.post(
        "/auth/register",
        json={"email": "founder@example.com", "password": "password123"},
        headers={"X-Forwarded-For": "198.51.100.4"},
    )
    assert registered.status_code == 201
    token = registered.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.post(
        "/auth/login", json={"email": "founder@example.com", "password": "wrong-password"}
    ).status_code == 401
    project = client.post("/projects", json={"name": "AuditProbe"}, headers=headers).json()
    # An incomplete profile causes a researched draft failure path, not an audit leak.
    draft = client.post(f"/projects/{project['id']}/research", json={}, headers=headers)
    assert draft.status_code == 422

    full_project = client.post("/projects", json={
        "name": "AuditMarket",
        "productProfile": {
            "productName": "AuditMarket",
            "productDescription": "A product for checking audit records.",
            "targetCustomer": "Small retailers",
            "region": "India",
            "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
        },
    }, headers=headers).json()
    run = client.post(f"/projects/{full_project['id']}/research", json={}, headers=headers).json()
    client.post(f"/projects/{full_project['id']}/research/{run['id']}/confirm", headers=headers)
    client.post(f"/projects/{full_project['id']}/dashboard", json={}, headers=headers)
    client.post(f"/projects/{full_project['id']}/agents", json={
        "key": "audit_agent", "name": "Audit Agent", "description": "Collects evidence.",
        "template": "market_research", "capabilities": ["source_collection"],
        "permissions": ["search_sources", "call_llm", "read_claims", "write_artifacts"],
        "defaultBudget": {"maxIterations": 1, "maxQueries": 2, "maxModelCalls": 2, "maxSources": 5, "timeoutSeconds": 30},
        "maxBudget": {"maxIterations": 3, "maxQueries": 12, "maxModelCalls": 8, "maxSources": 30, "timeoutSeconds": 240},
    }, headers=headers)
    client.close()

    audit_repo = SqlAuditRepository(database_url)
    service = AuditService(audit_repo, hash_salt="integration-test-secret-integration-test-secret")
    records = service.list  # sync call in async context avoided below
    import asyncio

    stored = asyncio.run(records(AuditQuery(limit=200)))
    actions = [item.action for item in stored]
    assert "auth.registered" in actions
    assert "auth.login_failed" in actions
    assert "run.created" in actions
    assert "run.confirmed" in actions
    assert "dashboard.created" in actions
    assert "agent.created" in actions
    assert "run.finished" in actions
    blob = str([item.details for item in stored])
    assert "password123" not in blob
    assert "wrong-password" not in blob
    assert registered.json()["token"] not in blob
