"""Additive M4 hardening tables and user RBAC columns (no data loss)."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.infrastructure.metadata import (
    analytics_events_table,
    audit_logs_table,
    evaluation_results_table,
    evaluation_runs_table,
    rate_limit_overrides_table,
    run_metrics_table,
    sandbox_executions_table,
    sandbox_tools_table,
    worker_jobs_table,
)

revision = "0002_hardening"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None

_HARDENING_TABLES = (
    audit_logs_table,
    rate_limit_overrides_table,
    worker_jobs_table,
    run_metrics_table,
    analytics_events_table,
    evaluation_runs_table,
    evaluation_results_table,
    sandbox_tools_table,
    sandbox_executions_table,
)


def _has_column(bind, table: str, column: str) -> bool:
    return column in {item["name"] for item in sa.inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_column(bind, "users", "role"):
        op.add_column("users", sa.Column("role", sa.String(), nullable=False, server_default="user"))
    if not _has_column(bind, "users", "approval_status"):
        op.add_column(
            "users", sa.Column("approval_status", sa.String(), nullable=False, server_default="approved")
        )
    if not _has_column(bind, "users", "created_at"):
        op.add_column("users", sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
    for column in ("role", "approval_status"):
        index_name = f"ix_users_{column}"
        if index_name not in {item["name"] for item in sa.inspect(bind).get_indexes("users")}:
            op.create_index(index_name, "users", [column])
    for table in _HARDENING_TABLES:
        table.create(bind, checkfirst=True)


def downgrade() -> None:
    # Non-destructive migration policy: hardening columns/tables are never dropped.
    pass
