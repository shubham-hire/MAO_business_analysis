"""HTTP routes for the project dashboard and its immutable versions."""

from __future__ import annotations

from typing import Awaitable, Callable

from fastapi import APIRouter, Depends, Path, Request

from app.dashboards.schemas import DashboardDetail, DashboardEditRequest, DashboardVersion
from app.dashboards.service import DashboardService
from app.schemas import ApiModel


class DashboardCreateRequest(ApiModel):
    run_id: str | None = None
    title: str | None = None


class DashboardRollbackRequest(ApiModel):
    version_number: int = 1


def _service(request: Request) -> DashboardService:
    return request.app.state.dashboard_service


def build_dashboard_router(
    get_current_user_id: Callable[..., Awaitable[str]],
) -> APIRouter:
    router = APIRouter(tags=["dashboards"])

    async def require_project(
        project_id: str,
        request: Request,
        user_id: str = Depends(get_current_user_id),
    ) -> None:
        # Runs before body validation so foreign projects always return 404.
        await _service(request).workspace_service.get_project(project_id, user_id)

    @router.get("/projects/{project_id}/dashboard", response_model=DashboardDetail)
    async def get_dashboard(
        project_id: str,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> DashboardDetail:
        return await _service(request).get_dashboard(project_id, user_id)

    @router.post("/projects/{project_id}/dashboard", response_model=DashboardDetail, status_code=201)
    async def create_dashboard(
        project_id: str,
        request: Request,
        _project: None = Depends(require_project),
        payload: DashboardCreateRequest | None = None,
        user_id: str = Depends(get_current_user_id),
    ) -> DashboardDetail:
        return await _service(request).create_dashboard(
            project_id,
            user_id,
            run_id=payload.run_id if payload else None,
            title=payload.title if payload else None,
        )

    @router.post("/projects/{project_id}/dashboard/edits", response_model=DashboardDetail)
    async def apply_edits(
        project_id: str,
        payload: DashboardEditRequest,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> DashboardDetail:
        return await _service(request).apply_edits(project_id, user_id, payload)

    @router.post("/projects/{project_id}/dashboard/rollback", response_model=DashboardDetail)
    async def rollback(
        project_id: str,
        payload: DashboardRollbackRequest,
        request: Request,
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> DashboardDetail:
        return await _service(request).rollback(project_id, user_id, payload.version_number)

    @router.get("/projects/{project_id}/dashboard/versions/{version_number}", response_model=DashboardVersion)
    async def get_version(
        request: Request,
        project_id: str,
        version_number: int = Path(ge=1),
        _project: None = Depends(require_project),
        user_id: str = Depends(get_current_user_id),
    ) -> DashboardVersion:
        return await _service(request).get_version(project_id, user_id, version_number)

    return router


__all__ = ["build_dashboard_router"]
