"""Additive baseline adopting M0–M3 create_all schemas without data loss.

For a fresh database this creates every baseline table and its indexes.
For an existing database created by the historical per-module `create_all`,
`alembic stamp 0001_baseline` records adoption without recreating or dropping
anything. Downgrade is intentionally a no-op by non-destructive policy.
"""

from __future__ import annotations

from alembic import op

from app.infrastructure.metadata import (
    agent_executions_table,
    conversations_table,
    dashboard_versions_table,
    dashboards_table,
    events_table,
    messages_table,
    organization_members_table,
    organizations_table,
    product_profiles_table,
    projects_table,
    runs_table,
    user_agent_versions_table,
    user_agents_table,
    users_table,
)

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None

_BASELINE_TABLES = (
    users_table,
    runs_table,
    events_table,
    organizations_table,
    organization_members_table,
    projects_table,
    product_profiles_table,
    conversations_table,
    messages_table,
    dashboards_table,
    dashboard_versions_table,
    user_agents_table,
    user_agent_versions_table,
    agent_executions_table,
)


def upgrade() -> None:
    bind = op.get_bind()
    for table in _BASELINE_TABLES:
        table.create(bind, checkfirst=True)


def downgrade() -> None:
    # Non-destructive migration policy: baseline tables are never dropped.
    pass
