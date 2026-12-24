"""HTTP routes for the persistent, versioned user agent registry."""

from __future__ import annotations

from typing import Awaitable, Callable

from fastapi import APIRouter, Depends, Path, Request

from app.agent_builder.schemas import (
    UserAgentCreate,
    UserAgentDetail,
    UserAgentRollbackRequest,
    UserAgentSummary,
    UserAgentVersion,
    UserAgentVersionCreate,
)
from app.agent_builder.service import AgentService
from app.research.schemas import AgentDefinition


def _service(request: Request) -> AgentService:
    return request.app.state.agent_service


def build_agent_builder_router(
    get_current_user_id: Callable[..., Awaitable[str]],
) -> APIRouter:
    router = APIRouter(tags=["agent-builder"])

    async def require_project(
        project_id: str,
        request: Request,
        user_id: str = Depends(get_current_user_id),
    ) -> None:
        await _service(request).workspace_service.get_project(project_id, user_id)

    @router.get("/projects/{project_id}/agent-templates", response_model=list[AgentDefinition])
    async def list_templates(
        request: Request,
        project_id: str,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> list[AgentDefinition]:
        return _service(request).registry.list()

    @router.get("/projects/{project_id}/agents", response_model=list[UserAgentSummary])
    async def list_agents(
        request: Request,
        project_id: str,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> list[UserAgentSummary]:
        return await _service(request).list_agents(project_id, user_id)

    @router.post("/projects/{project_id}/agents", response_model=UserAgentDetail, status_code=201)
    async def create_agent(
        project_id: str,
        payload: UserAgentCreate,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> UserAgentDetail:
        return await _service(request).create_agent(project_id, user_id, payload)

    @router.get("/projects/{project_id}/agents/{agent_key}", response_model=UserAgentDetail)
    async def get_agent(
        project_id: str,
        agent_key: str,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> UserAgentDetail:
        return await _service(request).get_agent(project_id, user_id, agent_key)

    @router.post("/projects/{project_id}/agents/{agent_key}/versions", response_model=UserAgentDetail)
    async def create_version(
        project_id: str,
        agent_key: str,
        payload: UserAgentVersionCreate,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> UserAgentDetail:
        return await _service(request).create_version(project_id, user_id, agent_key, payload)

    @router.post("/projects/{project_id}/agents/{agent_key}/rollback", response_model=UserAgentDetail)
    async def rollback(
        project_id: str,
        agent_key: str,
        payload: UserAgentRollbackRequest,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> UserAgentDetail:
        return await _service(request).rollback(project_id, user_id, agent_key, payload)

    @router.get(
        "/projects/{project_id}/agents/{agent_key}/versions/{version_number}",
        response_model=UserAgentVersion,
    )
    async def get_version(
        request: Request,
        project_id: str,
        agent_key: str,
        version_number: int = Path(ge=1),
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> UserAgentVersion:
        return await _service(request).get_version(project_id, user_id, agent_key, version_number)

    return router


__all__ = ["build_agent_builder_router"]
