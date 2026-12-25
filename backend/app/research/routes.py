"""HTTP routes for project-linked research runs and SSE progress streaming."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.research.comparison import RunComparison
from app.research.schemas import ResearchDraftCreate, ResearchRunDetail, ResearchRunSummary
from app.research.service import ResearchService
from app.schemas import EventPage, MarketDefinitionProposal, ReportArtifact, RunStatus

TERMINAL_STATUSES = {
    RunStatus.COMPLETED,
    RunStatus.PARTIAL,
    RunStatus.FAILED,
    RunStatus.CANCELLED,
}
POLL_INTERVAL_SECONDS = 0.3
STREAM_TIMEOUT_SECONDS = 600.0
HEARTBEAT_EVERY_POLLS = 12


def _service(request: Request) -> ResearchService:
    return request.app.state.research_service


async def _queue_research_run(
    request: Request,
    background_tasks: BackgroundTasks,
    project_id: str,
    run_id: str,
    user_id: str,
    *,
    attempt: int | str = 1,
) -> None:
    dispatcher = getattr(request.app.state, "dispatcher", None)
    if dispatcher is not None and getattr(dispatcher, "enabled", False):
        await dispatcher.enqueue_research_run(run_id, user_id, project_id=project_id, attempt=attempt)
        return
    background_tasks.add_task(_service(request).execute, project_id, run_id, user_id)


def build_research_router(
    get_current_user_id: Callable[..., Awaitable[str]],
) -> APIRouter:
    router = APIRouter(tags=["research"])

    async def require_project(
        project_id: str,
        request: Request,
        user_id: str = Depends(get_current_user_id),
    ) -> None:
        # Runs before body validation so foreign projects always return 404.
        await _service(request).workspace_service.get_project(project_id, user_id)

    @router.post(
        "/projects/{project_id}/research",
        response_model=ResearchRunSummary,
        status_code=201,
    )
    async def create_draft(
        project_id: str,
        request: Request,
        _project: None = Depends(require_project),
        payload: ResearchDraftCreate | None = None,
        user_id: str = Depends(get_current_user_id),
    ) -> ResearchRunSummary:
        return await _service(request).create_draft(project_id, user_id, payload)

    @router.get(
        "/projects/{project_id}/research",
        response_model=list[ResearchRunSummary],
    )
    async def list_runs(
        project_id: str,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> list[ResearchRunSummary]:
        return await _service(request).list_runs(project_id, user_id)

    @router.get(
        "/projects/{project_id}/research/compare",
        response_model=RunComparison,
    )
    async def compare_runs(
        project_id: str,
        request: Request,
        base: str = Query(min_length=1),
        target: str = Query(min_length=1),
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> RunComparison:
        return await _service(request).compare_runs(project_id, base, target, user_id)

    @router.get(
        "/projects/{project_id}/research/{run_id}",
        response_model=ResearchRunDetail,
    )
    async def get_run(
        project_id: str,
        run_id: str,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> ResearchRunDetail:
        return await _service(request).get_run(project_id, run_id, user_id)

    @router.post(
        "/projects/{project_id}/research/{run_id}/confirm",
        response_model=ResearchRunSummary,
        status_code=202,
    )
    async def confirm_run(
        project_id: str,
        run_id: str,
        background_tasks: BackgroundTasks,
        request: Request,
        _project: None = Depends(require_project),
        payload: MarketDefinitionProposal | None = None,
        user_id: str = Depends(get_current_user_id),
    ) -> ResearchRunSummary:
        service = _service(request)
        result = await service.confirm_run(project_id, run_id, user_id, payload)
        await _queue_research_run(request, background_tasks, project_id, run_id, user_id)
        return result

    @router.post(
        "/projects/{project_id}/research/{run_id}/cancel",
        response_model=ResearchRunSummary,
    )
    async def cancel_run(
        project_id: str,
        run_id: str,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> ResearchRunSummary:
        return await _service(request).cancel_run(project_id, run_id, user_id)

    @router.post(
        "/projects/{project_id}/research/{run_id}/retry",
        response_model=ResearchRunSummary,
        status_code=202,
    )
    async def retry_run(
        project_id: str,
        run_id: str,
        background_tasks: BackgroundTasks,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> ResearchRunSummary:
        service = _service(request)
        result = await service.retry_run(project_id, run_id, user_id)
        await _queue_research_run(
            request, background_tasks, project_id, run_id, user_id,
            attempt=result.updated_at.isoformat(),
        )
        return result

    @router.get(
        "/projects/{project_id}/research/{run_id}/report",
        response_model=ReportArtifact,
    )
    async def get_report(
        project_id: str,
        run_id: str,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> ReportArtifact:
        return await _service(request).get_report(project_id, run_id, user_id)

    @router.get(
        "/projects/{project_id}/research/{run_id}/events",
        response_model=EventPage,
    )
    async def get_events(
        project_id: str,
        run_id: str,
        request: Request,
        after: str | None = Query(default=None),
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> EventPage:
        events = await _service(request).events(project_id, run_id, user_id, after)
        return EventPage(events=events)

    @router.get("/projects/{project_id}/research/{run_id}/events/stream")
    async def stream_events(
        project_id: str,
        run_id: str,
        request: Request,
        after: str | None = Query(default=None),
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> StreamingResponse:
        service = _service(request)
        # Validate ownership and existence before opening the stream so 404 is
        # returned as a normal HTTP status rather than inside an SSE body.
        await service.get_run(project_id, run_id, user_id)
        cursor = after or request.headers.get("last-event-id")

        dispatcher = getattr(request.app.state, "dispatcher", None)
        queue = getattr(request.app.state, "job_queue", None)
        notifications = (
            queue.subscribe_events(run_id).__aiter__()
            if dispatcher is not None and getattr(dispatcher, "enabled", False)
            and queue is not None and hasattr(queue, "subscribe_events")
            else None
        )

        async def iterator() -> AsyncIterator[str]:
            started = asyncio.get_running_loop().time()
            idle_polls = 0
            last_id = cursor
            while True:
                if await request.is_disconnected():
                    return
                events = await service.events(project_id, run_id, user_id, last_id)
                for event in events:
                    last_id = event.id
                    yield (
                        f"id: {event.id}\n"
                        f"event: {event.type}\n"
                        f"data: {event.model_dump_json()}\n\n"
                    )
                detail = await service.get_run(project_id, run_id, user_id)
                if detail.status in TERMINAL_STATUSES:
                    # Flush any final events written between the cursor read and
                    # the status read, then close deterministically.
                    tail = await service.events(project_id, run_id, user_id, last_id)
                    for event in tail:
                        last_id = event.id
                        yield (
                            f"id: {event.id}\n"
                            f"event: {event.type}\n"
                            f"data: {event.model_dump_json()}\n\n"
                        )
                    yield f'event: done\ndata: {json.dumps({"status": detail.status.value})}\n\n'
                    return
                if asyncio.get_running_loop().time() - started > STREAM_TIMEOUT_SECONDS:
                    yield 'event: stream_timeout\ndata: {"message": "Stream timeout; reconnect with the last event id."}\n\n'
                    return
                idle_polls += 1
                if idle_polls >= HEARTBEAT_EVERY_POLLS:
                    idle_polls = 0
                    yield ": heartbeat\n\n"
                if notifications is not None:
                    try:
                        await asyncio.wait_for(
                            anext(notifications),
                            timeout=POLL_INTERVAL_SECONDS * HEARTBEAT_EVERY_POLLS,
                        )
                    except (StopAsyncIteration, asyncio.TimeoutError):
                        pass
                else:
                    await asyncio.sleep(POLL_INTERVAL_SECONDS)

        return StreamingResponse(
            iterator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    return router


__all__ = ["build_research_router"]
