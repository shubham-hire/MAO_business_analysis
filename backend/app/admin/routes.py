"""Role-gated admin endpoints for approvals, audit queries, usage and health."""

from __future__ import annotations

from datetime import datetime
from typing import Awaitable, Callable

from fastapi import APIRouter, Depends, Query, Request

from app.admin.schemas import AdminHealth, ApprovalUpdate, UsageSummary, UserInfo
from app.audit.repository import AuditQuery
from app.audit.schemas import AuditRecord
from app.auth import AdminRequired, AuthPrincipal


def build_admin_router(
    get_current_principal: Callable[..., Awaitable[AuthPrincipal]],
    get_current_user_id: Callable[..., Awaitable[str]],
) -> APIRouter:
    router = APIRouter(tags=["admin"])

    async def require_admin(request: Request, principal: AuthPrincipal = Depends(get_current_principal)) -> AuthPrincipal:
        if principal.role != "admin":
            await request.app.state.audit_service.record(
                "security.permission_denied",
                actor_user_id=principal.user_id,
                actor_role=principal.role,
                target_type="admin",
                outcome="denied",
                details={"path": request.url.path},
            )
            raise AdminRequired("Administrator access is required.")
        return principal

    @router.get("/admin/users", response_model=list[UserInfo])
    async def list_users(
        request: Request,
        status: str | None = Query(default=None),
        limit: int = Query(default=100, ge=1, le=500),
        _admin: AuthPrincipal = Depends(require_admin),
    ) -> list[UserInfo]:
        records = await request.app.state.auth_service.repository.list(status=status, limit=limit)
        return [UserInfo(
            id=record.id,
            email=record.email,
            role=record.role,
            approval_status=record.approval_status,
            created_at=record.created_at,
        ) for record in records]

    @router.post("/admin/users/{user_id}/approval", response_model=UserInfo)
    async def set_approval(
        user_id: str,
        payload: ApprovalUpdate,
        request: Request,
        admin: AuthPrincipal = Depends(require_admin),
    ) -> UserInfo:
        record = await request.app.state.auth_service.set_approval_status(
            admin.user_id, user_id, payload.status
        )
        return UserInfo(
            id=record.id,
            email=record.email,
            role=record.role,
            approval_status=record.approval_status,
            created_at=record.created_at,
        )

    @router.get("/admin/audit-logs", response_model=list[AuditRecord])
    async def admin_audit_logs(
        request: Request,
        actor_user_id: str | None = Query(default=None),
        action: str | None = Query(default=None),
        target_type: str | None = Query(default=None),
        target_id: str | None = Query(default=None),
        project_id: str | None = Query(default=None),
        outcome: str | None = Query(default=None),
        since: datetime | None = Query(default=None),
        until: datetime | None = Query(default=None),
        limit: int = Query(default=100, ge=1, le=500),
        _admin: AuthPrincipal = Depends(require_admin),
    ) -> list[AuditRecord]:
        return await request.app.state.audit_service.list(AuditQuery(
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            project_id=project_id,
            outcome=outcome,
            since=since,
            until=until,
            limit=limit,
        ))

    @router.get("/projects/{project_id}/audit-logs", response_model=list[AuditRecord])
    async def project_audit_logs(
        project_id: str,
        request: Request,
        limit: int = Query(default=100, ge=1, le=500),
        user_id: str = Depends(get_current_user_id),
    ) -> list[AuditRecord]:
        await request.app.state.workspace_service.get_project(project_id, user_id)
        return await request.app.state.audit_service.list(AuditQuery(project_id=project_id, limit=limit))

    @router.get("/admin/usage", response_model=UsageSummary)
    async def usage(
        request: Request,
        _admin: AuthPrincipal = Depends(require_admin),
    ) -> UsageSummary:
        users = await request.app.state.auth_service.repository.list(limit=500)
        events = await request.app.state.audit_service.list(AuditQuery(limit=500))
        return UsageSummary(
            registered_users=len(users),
            pending_users=sum(1 for item in users if item.approval_status == "pending"),
            runs_created=sum(1 for item in events if item.action == "run.created"),
            audit_events=len(events),
        )

    @router.get("/admin/health", response_model=AdminHealth)
    async def health(request: Request, _admin: AuthPrincipal = Depends(require_admin)) -> AdminHealth:
        await request.app.state.auth_service.repository.list(limit=1)
        await request.app.state.audit_service.list(AuditQuery(limit=1))
        return AdminHealth(
            status="ok",
            database="ok",
            audit_store="ok",
            worker_mode=getattr(request.app.state.settings, "worker_mode", "inline"),
        )

    return router


__all__ = ["build_admin_router"]
