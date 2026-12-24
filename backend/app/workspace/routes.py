"""HTTP routes for projects, conversations and chat turns."""

from __future__ import annotations

from typing import Awaitable, Callable

from fastapi import APIRouter, BackgroundTasks, Depends, Request

from app.workspace.schemas import (
    ChatRequest,
    ChatResponse,
    Conversation,
    ConversationCreate,
    ConversationDetail,
    Project,
    ProjectCreate,
    ProjectUpdate,
)
from app.workspace.service import WorkspaceService


def _service(request: Request) -> WorkspaceService:
    return request.app.state.workspace_service


def build_workspace_router(
    get_current_user_id: Callable[..., Awaitable[str]],
) -> APIRouter:
    router = APIRouter(tags=["workspace"])

    @router.get("/projects", response_model=list[Project])
    async def list_projects(
        request: Request, user_id: str = Depends(get_current_user_id)
    ) -> list[Project]:
        return await _service(request).list_projects(user_id)

    @router.post("/projects", response_model=Project, status_code=201)
    async def create_project(
        payload: ProjectCreate,
        request: Request,
        user_id: str = Depends(get_current_user_id),
    ) -> Project:
        return await _service(request).create_project(user_id, payload)

    @router.get("/projects/{project_id}", response_model=Project)
    async def get_project(
        project_id: str, request: Request, user_id: str = Depends(get_current_user_id)
    ) -> Project:
        return await _service(request).get_project(project_id, user_id)

    @router.patch("/projects/{project_id}", response_model=Project)
    async def update_project(
        project_id: str,
        payload: ProjectUpdate,
        request: Request,
        user_id: str = Depends(get_current_user_id),
    ) -> Project:
        return await _service(request).update_project(project_id, user_id, payload)

    @router.get("/projects/{project_id}/conversations", response_model=list[Conversation])
    async def list_conversations(
        project_id: str, request: Request, user_id: str = Depends(get_current_user_id)
    ) -> list[Conversation]:
        return await _service(request).list_conversations(project_id, user_id)

    @router.post(
        "/projects/{project_id}/conversations", response_model=Conversation, status_code=201
    )
    async def create_conversation(
        project_id: str,
        request: Request,
        payload: ConversationCreate | None = None,
        user_id: str = Depends(get_current_user_id),
    ) -> Conversation:
        return await _service(request).create_conversation(project_id, user_id, payload)

    @router.get(
        "/projects/{project_id}/conversations/{conversation_id}",
        response_model=ConversationDetail,
    )
    async def get_conversation(
        project_id: str,
        conversation_id: str,
        request: Request,
        user_id: str = Depends(get_current_user_id),
    ) -> ConversationDetail:
        return await _service(request).get_conversation_detail(project_id, conversation_id, user_id)

    @router.post(
        "/projects/{project_id}/conversations/{conversation_id}/messages",
        response_model=ChatResponse,
        status_code=201,
    )
    async def send_message(
        project_id: str,
        conversation_id: str,
        payload: ChatRequest,
        background_tasks: BackgroundTasks,
        request: Request,
        user_id: str = Depends(get_current_user_id),
    ) -> ChatResponse:
        return await _service(request).send_message(
            project_id, conversation_id, user_id, payload, background_tasks=background_tasks
        )

    return router


__all__ = ["build_workspace_router"]
