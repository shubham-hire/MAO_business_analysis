"""Additive Alembic migration safety tests (fresh DB, legacy stamp, idempotency)."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.infrastructure.metadata import (
    audit_logs_table,
    metadata,
    run_metrics_table,
    runs_table,
    sandbox_tools_table,
    users_table,
    worker_jobs_table,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]


def make_config(db_url: str, monkeypatch: pytest.MonkeyPatch) -> Config:
    monkeypatch.setenv("DATABASE_URL", db_url)
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", db_url)
    return config


def test_upgrade_head_on_fresh_sqlite_and_idempotency(tmp_path, monkeypatch) -> None:
    db_url = f"sqlite:///{tmp_path}/fresh.db"
    config = make_config(db_url, monkeypatch)
    command.upgrade(config, "head")
    # Running upgrade twice is safe and non-destructive.
    command.upgrade(config, "head")

    engine = sa.create_engine(db_url)
    inspector = sa.inspect(engine)
    tables = set(inspector.get_table_names())
    assert {
        "alembic_version",
        "users",
        "runs",
        "events",
        "projects",
        "dashboards",
        "user_agents",
        "agent_executions",
        "audit_logs",
        "worker_jobs",
        "run_metrics",
        "analytics_events",
        "evaluation_runs",
        "evaluation_results",
        "sandbox_tools",
        "sandbox_executions",
    }.issubset(tables)
    columns = {item["name"] for item in inspector.get_columns("users")}
    assert {"role", "approval_status", "created_at"}.issubset(columns)
    role_default = next(item["default"] for item in inspector.get_columns("users") if item["name"] == "role")
    assert role_default is not None and "user" in str(role_default)

    with engine.begin() as connection:
        connection.execute(users_table.insert().values(
            id="user-1", email="founder@example.com", password_hash="hashed"
        ))
        connection.execute(runs_table.insert().values(id="run-1", owner_id="user-1", snapshot="{}"))
        connection.execute(audit_logs_table.insert().values(
            id="audit-1",
            timestamp=sa.func.current_timestamp(),
            actor_user_id="user-1",
            actor_role="user",
            action="run.created",
            target_type="run",
            target_id="run-1",
            outcome="success",
            details="{}",
        ))
    engine.dispose()


def test_stamp_legacy_schema_then_upgrade_preserves_data(tmp_path, monkeypatch) -> None:
    db_url = f"sqlite:///{tmp_path}/legacy.db"
    engine = sa.create_engine(db_url)
    baseline_names = {
        "users", "runs", "events", "organizations", "organization_members",
        "projects", "product_profiles", "conversations", "messages",
        "dashboards", "dashboard_versions", "user_agents",
        "user_agent_versions", "agent_executions",
    }
    for name in baseline_names:
        metadata.tables[name].create(engine, checkfirst=True)
    # Simulate the true M3 users table (3 columns) so 0002 must add RBAC columns.
    with engine.begin() as connection:
        connection.execute(sa.text("DROP TABLE users"))
        connection.execute(sa.text(
            "CREATE TABLE users (id VARCHAR PRIMARY KEY, email VARCHAR NOT NULL UNIQUE, "
            "password_hash VARCHAR NOT NULL)"
        ))
        connection.execute(sa.text("CREATE INDEX ix_users_email ON users (email)"))
    with engine.begin() as connection:
        connection.execute(users_table.insert().values(
            id="user-old", email="old@example.com", password_hash="legacy-hash"
        ))
        connection.execute(runs_table.insert().values(
            id="run-old", owner_id="user-old", snapshot='{"legacy": true}'
        ))
    engine.dispose()

    config = make_config(db_url, monkeypatch)
    command.stamp(config, "0001_baseline")
    command.upgrade(config, "head")

    check = sa.create_engine(db_url)
    with check.connect() as connection:
        user = connection.execute(
            sa.text("SELECT id, email, password_hash, role, approval_status FROM users WHERE id = 'user-old'")
        ).first()
        run = connection.execute(sa.text("SELECT snapshot FROM runs WHERE id = 'run-old'")).first()
    assert user is not None
    assert user[0] == "user-old" and user[1] == "old@example.com" and user[2] == "legacy-hash"
    assert user[3] == "user" and user[4] == "approved"
    assert run is not None and run[0] == '{"legacy": true}'
    assert set(sa.inspect(check).get_table_names()) >= baseline_names | {
        "audit_logs", "worker_jobs", "run_metrics", "sandbox_tools"
    }
    check.dispose()


def test_migrations_are_additive_only() -> None:
    versions = sorted((BACKEND_DIR / "migrations" / "versions").glob("0*.py"))
    assert [path.name for path in versions] == [
        "0001_baseline.py",
        "0002_hardening.py",
        "0003_pgvector.py",
    ]
    for path in versions:
        text = path.read_text()
        assert "drop_table" not in text
        assert "drop_column" not in text
        assert "DELETE FROM" not in text.upper()


def test_pgvector_revision_is_noop_on_sqlite(tmp_path, monkeypatch) -> None:
    db_url = f"sqlite:///{tmp_path}/pgvector.db"
    config = make_config(db_url, monkeypatch)
    command.upgrade(config, "head")
    engine = sa.create_engine(db_url)
    assert "evidence_embeddings" not in sa.inspect(engine).get_table_names()
    engine.dispose()
