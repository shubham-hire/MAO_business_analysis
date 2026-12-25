"""Durable worker loop with leases, idempotency and stale-lease recovery."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from app.workers.queue import JobLease, JobQueue

_logger = logging.getLogger(__name__)


class WorkerLoop:
    def __init__(
        self,
        queue: JobQueue,
        *,
        research_orchestrator: Any,
        agent_execution_manager: Any,
        audit_service: Any = None,
        consumer_id: str | None = None,
        queues: tuple[str, ...] = ("research", "agent_exec"),
        visibility_timeout_seconds: float = 120.0,
        max_concurrent: int = 2,
        poll_seconds: float = 0.25,
    ) -> None:
        self.queue = queue
        self.research_orchestrator = research_orchestrator
        self.agent_execution_manager = agent_execution_manager
        self.audit_service = audit_service
        self.consumer_id = consumer_id or f"worker-{uuid.uuid4().hex[:8]}"
        self.queues = queues
        self.visibility_timeout_seconds = visibility_timeout_seconds
        self.max_concurrent = max(1, max_concurrent)
        self.poll_seconds = poll_seconds
        self._semaphore = asyncio.Semaphore(self.max_concurrent)
        self._tasks: set[asyncio.Task[None]] = set()
        self._stop = asyncio.Event()

    @staticmethod
    def _error_code(error: Exception) -> str:
        return f"worker_{type(error).__name__.lower()}"

    async def recover(self) -> int:
        count = await self.queue.recover_stale(self.consumer_id, self.visibility_timeout_seconds)
        if count and self.audit_service is not None:
            await self.audit_service.record(
                "worker.stale_leases_recovered", actor_role="system",
                target_type="worker", target_id=self.consumer_id,
                details={"count": count},
            )
        return count

    async def handle_lease(self, lease: JobLease) -> None:
        try:
            payload = lease.job.payload
            if lease.job.kind == "research_run":
                await self.research_orchestrator.run(
                    payload["run_id"], lease.job.owner_id, project_id=payload.get("project_id")
                )
            elif lease.job.kind == "agent_execution":
                await self.agent_execution_manager.execute(
                    payload["execution_id"], payload["project_id"], lease.job.owner_id
                )
            else:
                raise ValueError(f"unknown job kind: {lease.job.kind}")
            await self.queue.ack(lease)
            if self.audit_service is not None:
                await self.audit_service.record(
                    "worker.job_acknowledged", actor_role="system",
                    target_type="worker_job", target_id=lease.job.id,
                    project_id=lease.job.project_id,
                    details={"kind": lease.job.kind, "attempts": lease.attempts},
                )
        except Exception as error:
            code = self._error_code(error)
            _logger.warning("Worker job %s failed (%s).", lease.job.id, type(error).__name__)
            await self.queue.fail(lease, code)
            if self.audit_service is not None:
                await self.audit_service.record(
                    "worker.job_failed", actor_role="system", outcome="failure",
                    target_type="worker_job", target_id=lease.job.id,
                    project_id=lease.job.project_id, details={"error_code": code},
                )

    async def process_once(self) -> bool:
        """Claim and handle a single job; returns True when work was done."""
        for queue_name in self.queues:
            lease = await self.queue.claim(queue_name, self.consumer_id, self.visibility_timeout_seconds)
            if lease is not None:
                await self.handle_lease(lease)
                return True
        return False

    async def _heartbeat_loop(self) -> None:
        while not self._stop.is_set():
            await self.queue.heartbeat(self.consumer_id, self.queues)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=10.0)
            except asyncio.TimeoutError:
                continue

    async def run_forever(self) -> None:
        await self.recover()
        heartbeat_task = asyncio.create_task(self._heartbeat_loop())
        try:
            while not self._stop.is_set():
                if self._semaphore.locked():
                    await asyncio.sleep(self.poll_seconds)
                    continue
                worked = False
                for queue_name in self.queues:
                    lease = await self.queue.claim(
                        queue_name, self.consumer_id, self.visibility_timeout_seconds
                    )
                    if lease is not None:
                        worked = True
                        await self._semaphore.acquire()
                        task = asyncio.create_task(self._run_with_semaphore(lease))
                        self._tasks.add(task)
                        task.add_done_callback(self._tasks.discard)
                        break
                if not worked:
                    await asyncio.sleep(self.poll_seconds)
        finally:
            self._stop.set()
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass
            if self._tasks:
                await asyncio.gather(*list(self._tasks), return_exceptions=True)

    async def _run_with_semaphore(self, lease: JobLease) -> None:
        try:
            await self.handle_lease(lease)
        finally:
            self._semaphore.release()

    def stop(self) -> None:
        self._stop.set()


__all__ = ["WorkerLoop"]
