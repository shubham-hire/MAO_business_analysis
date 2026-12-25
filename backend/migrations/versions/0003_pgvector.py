"""Optional pgvector table for semantic evidence retrieval (PostgreSQL only).

No external embedding API is called by this migration; the table is provisioned
so a future opt-in semantic index can store vectors deterministically produced
by an approved local model. SQLite is an explicit no-op.
"""

from __future__ import annotations

import logging
import os

from alembic import op

logger = logging.getLogger(__name__)

revision = "0003_pgvector"
down_revision = "0002_hardening"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        logger.info("Skipping pgvector revision on non-PostgreSQL dialect %s", bind.dialect.name)
        return
    if os.environ.get("PGVECTOR_ENABLED", "").strip().lower() not in {"1", "true", "yes", "on"}:
        logger.info("Skipping pgvector revision because PGVECTOR_ENABLED is not true")
        return
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS evidence_embeddings (
            id VARCHAR PRIMARY KEY,
            run_id VARCHAR NOT NULL,
            claim_id VARCHAR NOT NULL,
            source_id VARCHAR NOT NULL,
            model VARCHAR NOT NULL,
            embedding vector(768) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_evidence_embeddings_run_id ON evidence_embeddings (run_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_evidence_embeddings_claim_id ON evidence_embeddings (claim_id)")
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_evidence_embeddings_vector
        ON evidence_embeddings USING hnsw (embedding vector_cosine_ops)
        """
    )


def downgrade() -> None:
    pass
