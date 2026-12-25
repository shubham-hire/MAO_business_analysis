"""Shared SQLAlchemy Core schema for M0–M3 baseline and M4 hardening tables.

All repositories import their Table objects from here so Alembic has a single
source of truth. Baseline table definitions match the historical per-module
`MetaData().create_all()` schemas exactly, allowing existing databases to be
stamped without dropping or rewriting data.
"""

from __future__ import annotations

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
)
from sqlalchemy.engine import Engine

metadata = MetaData()

# --- M0–M3 baseline (exact legacy column definitions) ------------------------

users_table = Table(
    "users",
    metadata,
    Column("id", String, primary_key=True),
    Column("email", String, nullable=False, unique=True, index=True),
    Column("password_hash", String, nullable=False),
    # M4 additive RBAC columns; 0002_hardening adds them to legacy databases.
    Column("role", String, nullable=False, server_default="user", index=True),
    Column("approval_status", String, nullable=False, server_default="approved", index=True),
    Column("created_at", DateTime(timezone=True), nullable=True),
)

runs_table = Table(
    "runs",
    metadata,
    Column("id", String, primary_key=True),
    Column("owner_id", String, nullable=False, index=True),
    Column("snapshot", String, nullable=False),
)
events_table = Table(
    "events",
    metadata,
    # seq is the surrogate primary key: SQLite only autoincrements an integer PK.
    Column("seq", Integer, primary_key=True, autoincrement=True),
    Column("id", String, nullable=False, index=True),
    Column("run_id", String, nullable=False, index=True),
    Column("payload", String, nullable=False),
)

organizations_table = Table(
    "organizations",
    metadata,
    Column("id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
organization_members_table = Table(
    "organization_members",
    metadata,
    Column("organization_id", String, primary_key=True),
    Column("user_id", String, primary_key=True),
    Column("role", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
projects_table = Table(
    "projects",
    metadata,
    Column("id", String, primary_key=True),
    Column("organization_id", String, nullable=False, index=True),
    Column("created_by", String, nullable=False),
    Column("name", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
product_profiles_table = Table(
    "product_profiles",
    metadata,
    Column("project_id", String, primary_key=True),
    Column("product_name", String, nullable=True),
    Column("product_description", Text, nullable=False),
    Column("target_customer", String, nullable=False),
    Column("region", String, nullable=False),
    Column("price_minimum", Float, nullable=True),
    Column("price_maximum", Float, nullable=True),
    Column("price_currency", String, nullable=True),
    Column("competitors", Text, nullable=False),
    Column("additional_context", Text, nullable=True),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
conversations_table = Table(
    "conversations",
    metadata,
    Column("id", String, primary_key=True),
    Column("project_id", String, nullable=False, index=True),
    Column("title", String, nullable=False),
    Column("summary", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
messages_table = Table(
    "messages",
    metadata,
    Column("seq", Integer, primary_key=True, autoincrement=True),
    Column("id", String, nullable=False, unique=True, index=True),
    Column("conversation_id", String, nullable=False, index=True),
    Column("role", String, nullable=False),
    Column("content", Text, nullable=False),
    Column("intent", String, nullable=True),
    Column("provider", String, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

dashboards_table = Table(
    "dashboards",
    metadata,
    Column("id", String, primary_key=True),
    Column("project_id", String, nullable=False, unique=True, index=True),
    Column("owner_id", String, nullable=False, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
dashboard_versions_table = Table(
    "dashboard_versions",
    metadata,
    Column("dashboard_id", String, primary_key=True),
    Column("version_number", Integer, primary_key=True),
    Column("payload", Text, nullable=False),
)

user_agents_table = Table(
    "user_agents",
    metadata,
    Column("id", String, primary_key=True),
    Column("organization_id", String, nullable=False, index=True),
    Column("key", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
user_agent_versions_table = Table(
    "user_agent_versions",
    metadata,
    Column("agent_id", String, primary_key=True),
    Column("version_number", Integer, primary_key=True),
    Column("payload", Text, nullable=False),
)

agent_executions_table = Table(
    "agent_executions",
    metadata,
    Column("id", String, primary_key=True),
    Column("project_id", String, nullable=False, index=True),
    Column("owner_id", String, nullable=False, index=True),
    Column("agent_key", String, nullable=False),
    Column("status", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("payload", Text, nullable=False),
)

# --- M4 hardening (additive-only) --------------------------------------------

audit_logs_table = Table(
    "audit_logs",
    metadata,
    Column("id", String, primary_key=True),
    Column("timestamp", DateTime(timezone=True), nullable=False, index=True),
    Column("actor_user_id", String, nullable=True, index=True),
    Column("actor_role", String, nullable=False),
    Column("action", String, nullable=False, index=True),
    Column("target_type", String, nullable=False),
    Column("target_id", String, nullable=True),
    Column("project_id", String, nullable=True, index=True),
    Column("outcome", String, nullable=False),
    Column("ip_hash", String, nullable=True),
    Column("details", Text, nullable=False),
)

rate_limit_overrides_table = Table(
    "rate_limit_overrides",
    metadata,
    Column("user_id", String, primary_key=True),
    Column("multiplier", Float, nullable=False),
    Column("note", String, nullable=True),
    Column("updated_by", String, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

worker_jobs_table = Table(
    "worker_jobs",
    metadata,
    Column("id", String, primary_key=True),
    Column("queue", String, nullable=False, index=True),
    Column("owner_id", String, nullable=False, index=True),
    Column("project_id", String, nullable=True, index=True),
    Column("payload", Text, nullable=False),
    Column("idempotency_key", String, nullable=False, unique=True),
    Column("status", String, nullable=False, index=True),
    Column("attempts", Integer, nullable=False),
    Column("lease_owner", String, nullable=True),
    Column("lease_expires_at", DateTime(timezone=True), nullable=True),
    Column("heartbeat_at", DateTime(timezone=True), nullable=True),
    Column("error_code", String, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

run_metrics_table = Table(
    "run_metrics",
    metadata,
    Column("id", String, primary_key=True),
    Column("run_id", String, nullable=False, index=True),
    Column("owner_id", String, nullable=False, index=True),
    Column("stage", String, nullable=False),
    Column("duration_ms", Float, nullable=False),
    Column("query_count", Integer, nullable=False),
    Column("model_call_count", Integer, nullable=False),
    Column("token_count", Integer, nullable=True),
    Column("estimated_cost_inr", Float, nullable=True),
    Column("cost_basis", String, nullable=False),
    Column("error_code", String, nullable=True),
    Column("recorded_at", DateTime(timezone=True), nullable=False),
)

analytics_events_table = Table(
    "analytics_events",
    metadata,
    Column("id", String, primary_key=True),
    Column("timestamp", DateTime(timezone=True), nullable=False, index=True),
    Column("user_hash", String, nullable=False, index=True),
    Column("event_type", String, nullable=False, index=True),
    Column("project_id", String, nullable=True),
    Column("run_id", String, nullable=True),
    Column("metadata", Text, nullable=False),
)

evaluation_runs_table = Table(
    "evaluation_runs",
    metadata,
    Column("id", String, primary_key=True),
    Column("dataset_version", String, nullable=False),
    Column("provider_mode", String, nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("completed_at", DateTime(timezone=True), nullable=True),
    Column("status", String, nullable=False),
    Column("summary", Text, nullable=True),
)

evaluation_results_table = Table(
    "evaluation_results",
    metadata,
    Column("evaluation_run_id", String, primary_key=True),
    Column("sample_id", String, primary_key=True),
    Column("payload", Text, nullable=False),
)

sandbox_tools_table = Table(
    "sandbox_tools",
    metadata,
    Column("id", String, primary_key=True),
    Column("organization_id", String, nullable=False, index=True),
    Column("owner_id", String, nullable=False, index=True),
    Column("name", String, nullable=False),
    Column("description", String, nullable=False),
    Column("language", String, nullable=False),
    Column("entrypoint", String, nullable=False),
    Column("code", Text, nullable=False),
    Column("code_hash", String, nullable=False),
    Column("input_schema", Text, nullable=False),
    Column("output_schema", Text, nullable=False),
    Column("timeout_seconds", Float, nullable=False),
    Column("memory_limit_mb", Integer, nullable=False),
    Column("enabled", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

sandbox_executions_table = Table(
    "sandbox_executions",
    metadata,
    Column("id", String, primary_key=True),
    Column("tool_id", String, nullable=False, index=True),
    Column("project_id", String, nullable=True, index=True),
    Column("owner_id", String, nullable=False, index=True),
    Column("status", String, nullable=False),
    Column("exit_code", Integer, nullable=True),
    Column("stdout_excerpt", Text, nullable=True),
    Column("stderr_excerpt", Text, nullable=True),
    Column("duration_ms", Float, nullable=True),
    Column("error_code", String, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("completed_at", DateTime(timezone=True), nullable=True),
)


def engine_kwargs(database_url: str) -> dict:
    kwargs: dict = {}
    if database_url.startswith("sqlite"):
        kwargs["poolclass"] = None
        kwargs["connect_args"] = {"check_same_thread": False}
    return kwargs


def build_engine(database_url: str, *, sqlite_single_connection: bool = True) -> Engine:
    """Create an engine; SQLite gets StaticPool for in-memory and file durability."""
    from sqlalchemy.pool import StaticPool

    kwargs: dict = {}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if sqlite_single_connection:
            kwargs["poolclass"] = StaticPool
    return create_engine(database_url, **kwargs)


def create_all(engine: Engine) -> None:
    """Additive checkfirst creation for offline/dev; production uses Alembic."""
    metadata.create_all(engine, checkfirst=True)


__all__ = [
    "agent_executions_table",
    "analytics_events_table",
    "audit_logs_table",
    "build_engine",
    "conversations_table",
    "create_all",
    "dashboard_versions_table",
    "dashboards_table",
    "evaluation_results_table",
    "evaluation_runs_table",
    "events_table",
    "metadata",
    "messages_table",
    "organization_members_table",
    "organizations_table",
    "product_profiles_table",
    "projects_table",
    "rate_limit_overrides_table",
    "run_metrics_table",
    "runs_table",
    "sandbox_executions_table",
    "sandbox_tools_table",
    "user_agent_versions_table",
    "user_agents_table",
    "users_table",
    "worker_jobs_table",
]
