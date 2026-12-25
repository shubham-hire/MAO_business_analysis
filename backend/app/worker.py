"""Worker process entrypoint: python -m app.worker"""

from __future__ import annotations

import asyncio
import logging
import os

from app.main import create_app
from app.workers.queue import build_job_queue
from app.workers.worker import WorkerLoop

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")


async def main() -> None:
    app = create_app()
    if app.state.settings.worker_mode != "redis":
        raise SystemExit("WORKER_MODE=redis is required to run the durable worker process.")
    queue = build_job_queue(app.state.settings)
    loop = WorkerLoop(
        queue,
        research_orchestrator=app.state.research_service.orchestrator,
        agent_execution_manager=app.state.agent_execution_manager,
        audit_service=app.state.audit_service,
        visibility_timeout_seconds=float(os.environ.get("WORKER_VISIBILITY_TIMEOUT_SECONDS", "120")),
        max_concurrent=int(os.environ.get("WORKER_MAX_CONCURRENT", "2")),
    )
    await loop.run_forever()


if __name__ == "__main__":
    asyncio.run(main())
