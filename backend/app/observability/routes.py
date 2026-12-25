"""Readiness and Prometheus metrics endpoints."""

from __future__ import annotations

from typing import Awaitable, Callable

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse

from app.auth import AdminRequired, AuthPrincipal
from app.observability.metrics import metrics


def build_observability_router(
    get_current_principal: Callable[..., Awaitable[AuthPrincipal]],
) -> APIRouter:
    router = APIRouter(tags=["observability"])

    @router.get("/readyz")
    async def readyz(request: Request) -> JSONResponse:
        checks: dict[str, str] = {}
        try:
            await request.app.state.auth_service.repository.list(limit=1)
            checks["database"] = "ok"
        except Exception:
            checks["database"] = "unavailable"
        if request.app.state.settings.worker_mode == "redis":
            queue = getattr(request.app.state, "job_queue", None)
            redis = getattr(queue, "redis", None)
            try:
                if redis is None:
                    checks["redis"] = "unavailable"
                else:
                    await redis.ping()
                    checks["redis"] = "ok"
                    checks["queue_depth"] = str(await queue.depth("research"))
            except Exception:
                checks["redis"] = "unavailable"
        healthy = all(value == "ok" for value in checks.values())
        return JSONResponse(status_code=200 if healthy else 503, content={"status": "ok" if healthy else "degraded", "checks": checks})

    @router.get("/metrics")
    async def prometheus_metrics(
        request: Request,
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> PlainTextResponse:
        if principal.role != "admin":
            raise AdminRequired("Administrator access is required for metrics.")
        queue = getattr(request.app.state, "job_queue", None)
        if queue is not None:
            for name in ("research", "agent_exec"):
                try:
                    metrics.gauge("queue_depth", float(await queue.depth(name)), queue=name)
                except Exception:
                    continue
        return PlainTextResponse(metrics.render(), media_type="text/plain; version=0.0.4")

    return router


__all__ = ["build_observability_router"]
