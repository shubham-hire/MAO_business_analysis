from __future__ import annotations

import json
import time

from fastapi import BackgroundTasks, Depends, FastAPI, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import Field

from app.audit.service import AuditService
from app.agent_builder.execution_routes import build_agent_execution_router
from app.agent_builder.runtime import AgentExecutionInputError, AgentExecutionManager
from app.agent_builder.routes import build_agent_builder_router
from app.agent_builder.service import (
    AgentAlreadyExists,
    AgentNotFound,
    AgentPolicyError,
    AgentService,
    AgentVersionConflict,
)
from app.agents.contracts import AgentBudget
from app.admin.routes import build_admin_router
from app.auth import (
    AccountNotApproved,
    AdminRequired,
    AuthPrincipal,
    AuthService,
    EmailAlreadyRegistered,
    InvalidCredentials,
    RegistrationInvalid,
)
from app.config import (
    Settings,
    build_agent_execution_repository,
    build_agent_repository,
    build_audit_repository,
    build_auth_service,
    build_dashboard_repository,
    build_llm_provider,
    build_repository,
    build_source_provider,
    build_workspace_service,
)
from app.dashboards.routes import build_dashboard_router
from app.dashboards.service import (
    DashboardAlreadyExists,
    DashboardEditError,
    DashboardNoEvidenceRun,
    DashboardNotFound,
    DashboardService,
    DashboardVersionConflict,
)
from app.dashboards.validator import DashboardValidationError
from app.domain.run_service import InvalidTransition, MissingReport, MissingRun, RunService
from app.infrastructure.repository import RunRepository
from app.orchestration.pipeline import DeterministicPipeline
from app.orchestration.runner import RunRunner
from app.providers.protocols import SourceProvider
from app.observability.logging import configure_logging
from app.observability.metrics import metrics
from app.observability.routes import build_observability_router
from app.observability.run_metrics import RunMetricRecorder
from app.security.rate_limit import RateLimitExceeded, RateLimitService, build_rate_limiter
from app.research.comparison import SameRunComparisonError
from app.research.routes import build_research_router
from app.research.service import ResearchProfileIncomplete, ResearchService
from app.schemas import (
    ApiModel,
    EventPage,
    MarketDefinitionProposal,
    ProductIntake,
    RefinementRequest,
    ReportArtifact,
    RunDetail,
    RunEvent,
    RunSummary,
)
from app.workers.dispatch import JobDispatcher
from app.workers.queue import build_job_queue
from app.workspace.routes import build_workspace_router
from app.workspace.service import ConversationNotFound, ProjectNotFound, WorkspaceService

_bearer_scheme = HTTPBearer(auto_error=False)


class AuthRequest(ApiModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=200)


class AuthResponse(ApiModel):
    user_id: str
    email: str
    token: str
    role: str = "user"
    approval_status: str = "approved"


def create_app(
    repository: RunRepository | None = None,
    runner: RunRunner | None = None,
    settings: Settings | None = None,
    source_provider: SourceProvider | None = None,
    auth_service: AuthService | None = None,
    workspace_service: WorkspaceService | None = None,
) -> FastAPI:
    resolved_settings = settings or Settings.from_env()
    if resolved_settings.json_logs:
        configure_logging(json_output=True)
    app = FastAPI(
        title="Tracer Market Feasibility API",
        version="0.1.0",
        description="Deterministic run control plane for evidence-first market research.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(resolved_settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.settings = resolved_settings
    app.state.repository = repository or build_repository(app.state.settings)
    app.state.audit_service = AuditService(
        build_audit_repository(app.state.settings),
        hash_salt=app.state.settings.auth_secret,
    )
    app.state.rate_limit_service = RateLimitService(
        build_rate_limiter(app.state.settings), app.state.settings
    )
    app.state.job_queue = build_job_queue(app.state.settings)
    app.state.dispatcher = JobDispatcher(
        app.state.settings, app.state.job_queue, app.state.audit_service
    )
    app.state.run_metrics = RunMetricRecorder(app.state.settings)
    app.state.service = RunService(
        app.state.repository,
        on_finished=app.state.run_metrics.record,
    )
    app.state.service.audit_service = app.state.audit_service
    if app.state.dispatcher.enabled:
        async def _notify_run(run_id: str) -> None:
            await app.state.job_queue.publish_event(run_id, json.dumps({"type": "changed"}))

        app.state.service.event_notifier = _notify_run
    app.state.auth_service = auth_service or build_auth_service(app.state.settings)
    app.state.auth_service.audit_service = app.state.audit_service
    configured_provider = source_provider or build_source_provider(app.state.settings)
    configured_llm = build_llm_provider(app.state.settings)
    app.state.workspace_service = workspace_service or build_workspace_service(
        app.state.settings, configured_llm
    )
    market_budget = AgentBudget(
        max_iterations=app.state.settings.market_agent_max_iterations,
        max_queries=app.state.settings.market_agent_max_queries,
        max_model_calls=app.state.settings.market_agent_max_model_calls,
        max_sources=app.state.settings.market_agent_max_sources,
        timeout_seconds=app.state.settings.market_agent_timeout_seconds,
    )
    customer_budget = AgentBudget(
        max_iterations=app.state.settings.customer_agent_max_iterations,
        max_queries=app.state.settings.customer_agent_max_queries,
        max_model_calls=app.state.settings.customer_agent_max_model_calls,
        max_sources=app.state.settings.customer_agent_max_sources,
        timeout_seconds=app.state.settings.customer_agent_timeout_seconds,
    )
    claim_budget = AgentBudget(max_model_calls=app.state.settings.claim_agent_max_model_calls)
    app.state.runner = runner or RunRunner(
        app.state.service,
        DeterministicPipeline(configured_provider, configured_llm, market_budget, market_budget, customer_budget, claim_budget),
    )
    app.state.research_service = ResearchService(
        app.state.workspace_service,
        app.state.service,
        source_provider=configured_provider,
        llm_provider=configured_llm,
    )
    app.state.workspace_service.research_service = app.state.research_service
    app.state.dashboard_service = DashboardService(
        app.state.workspace_service,
        app.state.service,
        build_dashboard_repository(app.state.settings),
    )
    app.state.agent_service = AgentService(
        app.state.workspace_service,
        build_agent_repository(app.state.settings),
        app.state.research_service.registry,
    )
    app.state.agent_execution_manager = AgentExecutionManager(
        app.state.workspace_service,
        app.state.agent_service,
        app.state.service,
        build_agent_execution_repository(app.state.settings),
        source_provider=configured_provider,
        llm_provider=configured_llm,
        registry=app.state.research_service.registry,
    )
    for service in (
        app.state.dashboard_service,
        app.state.agent_service,
        app.state.agent_execution_manager,
    ):
        service.audit_service = app.state.audit_service
    app.state.workspace_service.dashboard_service = app.state.dashboard_service
    app.state.workspace_service.agent_service = app.state.agent_service
    app.state.workspace_service.agent_execution_manager = app.state.agent_execution_manager
    app.state.workspace_service.dispatcher = app.state.dispatcher

    @app.exception_handler(MissingRun)
    async def missing_run_handler(_request: Request, exc: MissingRun) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": {"code": "run_not_found", "message": f"Run {exc.args[0]} was not found.", "details": {}}})

    @app.exception_handler(MissingReport)
    async def missing_report_handler(_request: Request, exc: MissingReport) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": {"code": "report_not_available", "message": f"Run {exc.args[0]} has no report artifact yet.", "details": {}}})

    @app.exception_handler(InvalidTransition)
    async def invalid_transition_handler(_request: Request, exc: InvalidTransition) -> JSONResponse:
        return JSONResponse(status_code=409, content={"error": {"code": "invalid_state_transition", "message": str(exc), "details": {}}})

    @app.exception_handler(InvalidCredentials)
    async def invalid_credentials_handler(_request: Request, exc: InvalidCredentials) -> JSONResponse:
        return JSONResponse(status_code=401, content={"error": {"code": "invalid_credentials", "message": str(exc), "details": {}}})

    @app.exception_handler(EmailAlreadyRegistered)
    async def email_taken_handler(_request: Request, exc: EmailAlreadyRegistered) -> JSONResponse:
        return JSONResponse(status_code=409, content={"error": {"code": "email_already_registered", "message": "That email is already registered.", "details": {}}})

    @app.exception_handler(RegistrationInvalid)
    async def registration_invalid_handler(_request: Request, exc: RegistrationInvalid) -> JSONResponse:
        return JSONResponse(status_code=422, content={"error": {"code": "registration_invalid", "message": str(exc), "details": {}}})

    @app.exception_handler(AccountNotApproved)
    async def account_not_approved_handler(_request: Request, exc: AccountNotApproved) -> JSONResponse:
        return JSONResponse(status_code=403, content={"error": {"code": "account_not_approved", "message": str(exc), "details": {"status": exc.status}}})

    @app.exception_handler(AdminRequired)
    async def admin_required_handler(_request: Request, exc: AdminRequired) -> JSONResponse:
        return JSONResponse(status_code=403, content={"error": {"code": "admin_required", "message": str(exc), "details": {}}})

    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        decision = exc.decision
        metrics.inc("rate_limit_rejections_total", bucket=exc.bucket)
        await app.state.audit_service.record(
            "security.rate_limited",
            actor_user_id=getattr(request.state, "user_id", None),
            target_type="rate_limit",
            outcome="denied",
            details={"bucket": exc.bucket},
            ip_address=request.client.host if request.client else None,
        )
        return JSONResponse(
            status_code=429,
            content={"error": {"code": "rate_limit_exceeded", "message": str(exc), "details": {"bucket": exc.bucket}}},
            headers={
                "Retry-After": str(max(1, int(decision.reset_at - time.time()))),
                "X-RateLimit-Limit": str(decision.limit),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(int(decision.reset_at)),
            },
        )

    @app.exception_handler(ProjectNotFound)
    async def project_not_found_handler(_request: Request, exc: ProjectNotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": {"code": "project_not_found", "message": "That project was not found.", "details": {}}})

    @app.exception_handler(ConversationNotFound)
    async def conversation_not_found_handler(_request: Request, exc: ConversationNotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": {"code": "conversation_not_found", "message": "That conversation was not found.", "details": {}}})

    @app.exception_handler(SameRunComparisonError)
    async def same_run_comparison_handler(_request: Request, exc: SameRunComparisonError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"error": {"code": "same_run_comparison", "message": str(exc), "details": {}}})

    @app.exception_handler(ResearchProfileIncomplete)
    async def research_profile_incomplete_handler(_request: Request, exc: ResearchProfileIncomplete) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "research_profile_incomplete",
                    "message": str(exc),
                    "details": {"missingFields": exc.missing_fields},
                }
            },
        )

    @app.exception_handler(DashboardNotFound)
    async def dashboard_not_found_handler(_request: Request, exc: DashboardNotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": {"code": "dashboard_not_found", "message": "This project does not have a dashboard yet.", "details": {"id": str(exc)}}})

    @app.exception_handler(DashboardAlreadyExists)
    async def dashboard_exists_handler(_request: Request, exc: DashboardAlreadyExists) -> JSONResponse:
        return JSONResponse(status_code=409, content={"error": {"code": "dashboard_already_exists", "message": "A dashboard is already linked to this project.", "details": {}}})

    @app.exception_handler(DashboardVersionConflict)
    async def dashboard_version_conflict_handler(_request: Request, exc: DashboardVersionConflict) -> JSONResponse:
        return JSONResponse(status_code=409, content={"error": {"code": "dashboard_version_conflict", "message": str(exc), "details": {}}})

    @app.exception_handler(DashboardNoEvidenceRun)
    async def dashboard_no_run_handler(_request: Request, exc: DashboardNoEvidenceRun) -> JSONResponse:
        return JSONResponse(status_code=422, content={"error": {"code": "dashboard_no_evidence_run", "message": str(exc), "details": {}}})

    @app.exception_handler(DashboardEditError)
    async def dashboard_edit_error_handler(_request: Request, exc: DashboardEditError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"error": {"code": "dashboard_edit_invalid", "message": str(exc), "details": {}}})

    @app.exception_handler(DashboardValidationError)
    async def dashboard_binding_error_handler(_request: Request, exc: DashboardValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"error": {"code": "dashboard_invalid_binding", "message": str(exc), "details": {}}})

    @app.exception_handler(AgentNotFound)
    async def agent_not_found_handler(_request: Request, exc: AgentNotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": {"code": "agent_not_found", "message": f"Agent '{exc.args[0]}' was not found.", "details": {}}})

    @app.exception_handler(AgentAlreadyExists)
    async def agent_exists_handler(_request: Request, exc: AgentAlreadyExists) -> JSONResponse:
        return JSONResponse(status_code=409, content={"error": {"code": "agent_already_exists", "message": "An agent with that key already exists.", "details": {}}})

    @app.exception_handler(AgentVersionConflict)
    async def agent_version_conflict_handler(_request: Request, exc: AgentVersionConflict) -> JSONResponse:
        return JSONResponse(status_code=409, content={"error": {"code": "agent_version_conflict", "message": str(exc), "details": {}}})

    @app.exception_handler(AgentPolicyError)
    async def agent_policy_error_handler(_request: Request, exc: AgentPolicyError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"error": {"code": "agent_policy_violation", "message": str(exc), "details": {}}})

    @app.exception_handler(AgentExecutionInputError)
    async def agent_execution_input_error_handler(_request: Request, exc: AgentExecutionInputError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "agent_execution_missing_inputs",
                    "message": str(exc),
                    "details": {"missingFields": exc.missing_fields or []},
                }
            },
        )

    async def current_principal(
        request: Request,
        response: Response,
        credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    ) -> AuthPrincipal:
        token = credentials.credentials if credentials else None
        if not token:
            raise InvalidCredentials("A bearer token is required.")
        principal = await app.state.auth_service.principal_for_token(token)
        request.state.user_id = principal.user_id
        if app.state.settings.rate_limit_enabled:
            decision = await app.state.rate_limit_service.enforce(
                request.url.path, request.method, user_id=principal.user_id
            )
            if decision is not None:
                response.headers["X-RateLimit-Limit"] = str(decision.limit)
                response.headers["X-RateLimit-Remaining"] = str(decision.remaining)
                response.headers["X-RateLimit-Reset"] = str(int(decision.reset_at))
        return principal

    async def current_user_id(
        principal: AuthPrincipal = Depends(current_principal),
    ) -> str:
        if principal.approval_status != "approved":
            raise AccountNotApproved(principal.approval_status)
        return principal.user_id

    app.include_router(build_workspace_router(current_user_id))
    app.include_router(build_research_router(current_user_id))
    app.include_router(build_dashboard_router(current_user_id))
    app.include_router(build_agent_builder_router(current_user_id))
    app.include_router(build_agent_execution_router(current_user_id))
    app.include_router(build_admin_router(current_principal, current_user_id))
    app.include_router(build_observability_router(current_principal))

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    def _client_ip(request: Request) -> str | None:
        return request.client.host if request.client else None

    @app.post("/auth/register", response_model=AuthResponse, status_code=201)
    async def register(payload: AuthRequest, request: Request) -> AuthResponse:
        if app.state.settings.rate_limit_enabled:
            await app.state.rate_limit_service.enforce(
                request.url.path, request.method, ip_address=_client_ip(request)
            )
        session = await app.state.auth_service.register(payload.email, payload.password)
        return AuthResponse(
            user_id=session.user_id, email=session.email, token=session.token,
            role=session.role, approval_status=session.approval_status,
        )

    @app.post("/auth/login", response_model=AuthResponse)
    async def login(payload: AuthRequest, request: Request) -> AuthResponse:
        if app.state.settings.rate_limit_enabled:
            await app.state.rate_limit_service.enforce(
                request.url.path, request.method, ip_address=_client_ip(request)
            )
        session = await app.state.auth_service.login(payload.email, payload.password)
        return AuthResponse(
            user_id=session.user_id, email=session.email, token=session.token,
            role=session.role, approval_status=session.approval_status,
        )

    @app.get("/runs", response_model=list[RunSummary])
    async def list_runs(owner_id: str = Depends(current_user_id)) -> list[RunSummary]:
        return await app.state.service.list_runs(owner_id)

    @app.post("/runs", response_model=RunSummary, status_code=201)
    async def create_run(intake: ProductIntake, owner_id: str = Depends(current_user_id)) -> RunSummary:
        return await app.state.service.create_run(intake, owner_id)

    @app.get("/runs/{run_id}", response_model=RunDetail)
    async def get_run(run_id: str, owner_id: str = Depends(current_user_id)) -> RunDetail:
        return await app.state.service.get_run(run_id, owner_id)

    @app.post("/runs/{run_id}/market-definition", response_model=RunSummary, status_code=202)
    async def confirm_market_definition(
        run_id: str,
        definition: MarketDefinitionProposal,
        background_tasks: BackgroundTasks,
        owner_id: str = Depends(current_user_id),
    ) -> RunSummary:
        result = await app.state.service.confirm_market_definition(run_id, owner_id, definition)
        if app.state.dispatcher.enabled:
            await app.state.dispatcher.enqueue_research_run(run_id, owner_id)
        else:
            background_tasks.add_task(app.state.runner.run, run_id, owner_id)
        return result

    @app.get("/runs/{run_id}/report", response_model=ReportArtifact)
    async def get_report(run_id: str, owner_id: str = Depends(current_user_id)) -> ReportArtifact:
        return await app.state.service.get_report(run_id, owner_id)

    @app.get("/runs/{run_id}/export")
    async def export_report(run_id: str, owner_id: str = Depends(current_user_id)) -> Response:
        report = await app.state.service.get_report(run_id, owner_id)
        from app.orchestration.pdf_report import render_report_pdf

        pdf_bytes = render_report_pdf(report)
        safe_title = "".join(character if character.isalnum() or character in " -_" else "_" for character in report.title)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_title}.pdf"'},
        )

    @app.post("/runs/{run_id}/retry", response_model=RunSummary, status_code=202)
    async def retry_run(
        run_id: str,
        background_tasks: BackgroundTasks,
        owner_id: str = Depends(current_user_id),
    ) -> RunSummary:
        result = await app.state.service.retry_run(run_id, owner_id)
        if app.state.dispatcher.enabled:
            await app.state.dispatcher.enqueue_research_run(
                run_id, owner_id, attempt=result.updated_at.isoformat()
            )
        else:
            background_tasks.add_task(app.state.runner.run, run_id, owner_id)
        return result

    @app.post("/runs/{run_id}/refinements", response_model=RunEvent, status_code=201)
    async def add_refinement(
        run_id: str,
        request: RefinementRequest,
        owner_id: str = Depends(current_user_id),
    ) -> RunEvent:
        return await app.state.service.add_refinement(run_id, owner_id, request.message)

    @app.get("/runs/{run_id}/events", response_model=EventPage)
    async def get_events(
        run_id: str,
        after: str | None = Query(default=None),
        owner_id: str = Depends(current_user_id),
    ) -> EventPage:
        events = await app.state.repository.events(run_id, owner_id, after)
        if events is None:
            raise MissingRun(run_id)
        return EventPage(events=events)

    return app


app = create_app()
