"""HTTP routes for sandboxed agent executions and persisted execution history."""

from __future__ import annotations

from typing import Awaitable, Callable

from fastapi import APIRouter, BackgroundTasks, Depends, Request

from app.agent_builder.execution_schemas import (
    AgentExecutionCreate,
    AgentExecutionDetail,
    AgentExecutionSummary,
)
from app.agent_builder.runtime import AgentExecutionManager


def _manager(request: Request) -> AgentExecutionManager:
    return request.app.state.agent_execution_manager


def build_agent_execution_router(
    get_current_user_id: Callable[..., Awaitable[str]],
) -> APIRouter:
    router = APIRouter(tags=["agent-executions"])

    async def require_project(
        project_id: str,
        request: Request,
        user_id: str = Depends(get_current_user_id),
    ) -> None:
        await _manager(request).workspace_service.get_project(project_id, user_id)

    @router.post(
        "/projects/{project_id}/agents/{agent_key}/execute",
        response_model=AgentExecutionDetail,
        status_code=202,
    )
    async def execute_agent(
        project_id: str,
        agent_key: str,
        background_tasks: BackgroundTasks,
        request: Request,
        _project: None = Depends(require_project),
        payload: AgentExecutionCreate | None = None,
        user_id: str = Depends(get_current_user_id),
    ) -> AgentExecutionDetail:
        manager = _manager(request)
        execution = await manager.create_execution(project_id, user_id, agent_key, payload)
        dispatcher = getattr(request.app.state, "dispatcher", None)
        if dispatcher is not None and getattr(dispatcher, "enabled", False):
            await dispatcher.enqueue_agent_execution(execution.id, user_id, project_id=project_id)
        else:
            background_tasks.add_task(manager.execute, execution.id, project_id, user_id)
        return execution

    @router.get("/projects/{project_id}/agent-executions", response_model=list[AgentExecutionSummary])
    async def list_executions(
        request: Request,
        project_id: str,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> list[AgentExecutionSummary]:
        return await _manager(request).list_executions(project_id, user_id)

    @router.get(
        "/projects/{project_id}/agent-executions/{execution_id}",
        response_model=AgentExecutionDetail,
    )
    async def get_execution(
        project_id: str,
        execution_id: str,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> AgentExecutionDetail:
        return await _manager(request).get_execution(project_id, user_id, execution_id)

    @router.post(
        "/projects/{project_id}/agent-executions/{execution_id}/cancel",
        response_model=AgentExecutionDetail,
    )
    async def cancel_execution(
        project_id: str,
        execution_id: str,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> AgentExecutionDetail:
        return await _manager(request).cancel_execution(project_id, user_id, execution_id)

    return router


__all__ = ["build_agent_execution_router"]
