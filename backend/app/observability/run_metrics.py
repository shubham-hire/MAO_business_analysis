"""Persist per-stage time/usage metrics with honest cost measurement labels."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from app.config import Settings
from app.infrastructure.metadata import build_engine, create_all, run_metrics_table
from app.observability.metrics import metrics
from app.research.schemas import ResearchRunDetail


class RunMetricRecorder:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._engine = build_engine(settings.database_url) if settings.database_url != "memory" else None
        if self._engine is not None:
            create_all(self._engine)

    async def record(self, detail: ResearchRunDetail, owner_id: str) -> int:
        """Insert stage metrics once per run; returns number of rows inserted."""
        metrics.inc("runs_total", status=detail.status.value)
        if self._engine is None:
            return 0
        with self._engine.connect() as connection:
            existing = connection.execute(
                select(run_metrics_table.c.id).where(run_metrics_table.c.run_id == detail.id)
            ).first()
        if existing is not None:
            return 0
        now = datetime.now(timezone.utc)
        rows = []
        for stage in detail.stages:
            started = stage.started_at
            completed = stage.completed_at
            duration_ms = (
                max(0.0, (completed - started).total_seconds() * 1000.0)
                if started and completed else 0.0
            )
            if stage.state.value == "failed":
                metrics.inc("stage_failures_total", stage=stage.name)
            metrics.observe("run_duration_seconds", duration_ms / 1000.0, stage=stage.name)
            estimated_cost = None
            cost_basis = "not_measured"
            if (
                self.settings.cost_estimate_enabled
                and self.settings.tavily_search_cost_inr > 0
                and stage.query_count > 0
            ):
                estimated_cost = round(stage.query_count * self.settings.tavily_search_cost_inr, 4)
                cost_basis = "configured_unit_prices"
            rows.append({
                "id": f"metric-{uuid.uuid4().hex[:12]}",
                "run_id": detail.id,
                "owner_id": owner_id,
                "stage": stage.name,
                "duration_ms": duration_ms,
                "query_count": stage.query_count,
                "model_call_count": stage.model_call_count,
                "token_count": None,
                "estimated_cost_inr": estimated_cost,
                "cost_basis": cost_basis,
                "error_code": stage.error_code,
                "recorded_at": now,
            })
        with self._engine.begin() as connection:
            for row in rows:
                connection.execute(run_metrics_table.insert().values(**row))
        return len(rows)


__all__ = ["RunMetricRecorder"]
