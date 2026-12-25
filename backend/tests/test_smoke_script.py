"""Verify the Compose smoke script end-to-end against an inline SQLite app."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.providers.offline import StaticFixtureSourceProvider, fixture_source
from scripts.smoke_compose import run_smoke


def test_smoke_script_runs_full_journey(tmp_path) -> None:
    settings = Settings.from_env({
        "DATABASE_URL": f"sqlite:///{tmp_path}/smoke.db",
        "AUTH_SECRET": "smoke-test-secret-smoke-test-secret-1234",
        "ADMIN_EMAILS": "admin@example.com",
    })
    source = fixture_source(
        "India market report",
        "The Indian operations software market grew 16% in 2025.",
        "Research Org",
    )
    client = TestClient(create_app(settings=settings, source_provider=StaticFixtureSourceProvider([source])))
    client.post("/auth/register", json={"email": "admin@example.com", "password": "admin-password-123"})

    summary = run_smoke(
        client,
        timeout_seconds=10.0,
        admin_email="admin@example.com",
        admin_password="admin-password-123",
    )
    assert summary["ok"] is True
    assert summary["readyz"]["status"] == "ok"
    assert summary["sse_done"] is True
    assert summary["dashboard_versions"] == [1, 2, 3]
    assert summary["project_audit_events"] >= 3
    assert summary["admin_health"]["status"] == "ok"
    assert summary["metrics_has_queue_depth"] is True
    assert summary["metrics_has_runs_total"] is True
    client.close()
