"""Enqueue durable jobs when WORKER_MODE=redis; inline mode keeps BackgroundTasks."""

from __future__ import annotations

from typing import Any

from app.config import Settings
from app.workers.queue import JobQueue, make_job


class JobDispatcher:
    def __init__(self, settings: Settings, queue: JobQueue, audit_service: Any = None) -> None:
        self.settings = settings
        self.queue = queue
        self.audit_service = audit_service

    @property
    def enabled(self) -> bool:
        return self.settings.worker_mode == "redis"

    async def enqueue_research_run(
        self, run_id: str, owner_id: str, *, project_id: str | None = None, attempt: int | str = 1
    ) -> str | None:
        if not self.enabled:
            return None
        job = make_job(
            "research",
            "research_run",
            owner_id=owner_id,
            project_id=project_id,
            payload={"run_id": run_id, "project_id": project_id, "attempt": attempt},
            idempotency_key=f"research:{run_id}:{attempt}",
        )
        job_id = await self.queue.enqueue(job)
        if self.audit_service is not None:
            await self.audit_service.record(
                "worker.job_enqueued", actor_user_id=owner_id, target_type="worker_job",
                target_id=job_id, project_id=project_id,
                details={"kind": "research_run", "run_id": run_id},
            )
        return job_id

    async def enqueue_agent_execution(
        self, execution_id: str, owner_id: str, *, project_id: str
    ) -> str | None:
        if not self.enabled:
            return None
        job = make_job(
            "agent_exec",
            "agent_execution",
            owner_id=owner_id,
            project_id=project_id,
            payload={"execution_id": execution_id, "project_id": project_id},
            idempotency_key=f"agent_exec:{execution_id}",
        )
        job_id = await self.queue.enqueue(job)
        if self.audit_service is not None:
            await self.audit_service.record(
                "worker.job_enqueued", actor_user_id=owner_id, target_type="worker_job",
                target_id=job_id, project_id=project_id,
                details={"kind": "agent_execution", "execution_id": execution_id},
            )
        return job_id


__all__ = ["JobDispatcher"]
