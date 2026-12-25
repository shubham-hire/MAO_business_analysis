"""Sandboxed execution of persistent user agents with persisted history.

Execution only calls the shared vetted `StageExecutor` with permission-filtered
provider proxies, registry-validated budgets and bounded timeouts. No user code
or arbitrary tool is ever loaded or evaluated.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

from app.agent_builder.execution_repository import AgentExecutionRepository, AgentExecutionState
from app.agent_builder.execution_schemas import (
    TERMINAL_EXECUTION_STATUSES,
    AgentExecutionCreate,
    AgentExecutionDetail,
    AgentExecutionEvent,
    AgentExecutionInput,
    AgentExecutionResult,
    AgentExecutionStatus,
    ToolAuditRecord,
)
from app.agent_builder.service import AgentService, builtin_for_template
from app.agent_builder.tools import PermittedLLMProvider, PermittedSourceProvider, ToolAudit
from app.audit.emitter import AuditEmitter
from app.agents.contracts import AgentBudget
from app.domain.run_service import MissingRun, RunService
from app.domain.run_snapshot import RunSnapshot
from app.orchestration.stages import StageOutput
from app.providers.offline import UnavailableSourceProvider
from app.providers.protocols import LLMProvider, SourceProvider
from app.research.execution import ExecutionState, StageExecutor
from app.research.registry import AgentRegistry
from app.research.schemas import AgentTemplate, ResearchTaskSpec
from app.research.service import ResearchProfileIncomplete, ResearchService
from app.schemas import RunStatus, StageState
from app.workspace.service import WorkspaceService


class AgentExecutionInputError(Exception):
    """The requested execution lacks required project inputs."""

    def __init__(self, message: str, *, missing_fields: list[str] | None = None) -> None:
        self.missing_fields = missing_fields
        super().__init__(message)


_DOWNSTREAM_TEMPLATES = {
    AgentTemplate.CLAIM_EXTRACTION,
    AgentTemplate.EVIDENCE_VERIFICATION,
    AgentTemplate.FEASIBILITY_ASSESSMENT,
    AgentTemplate.REPORT_GENERATION,
}
_BUDGET_FIELDS = (
    "max_iterations",
    "max_queries",
    "max_model_calls",
    "max_sources",
    "timeout_seconds",
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AgentExecutionManager(AuditEmitter):
    def __init__(
        self,
        workspace_service: WorkspaceService,
        agent_service: AgentService,
        run_service: RunService,
        repository: AgentExecutionRepository,
        *,
        source_provider: SourceProvider | None = None,
        llm_provider: LLMProvider | None = None,
        registry: AgentRegistry | None = None,
    ) -> None:
        self.workspace_service = workspace_service
        self.agent_service = agent_service
        self.run_service = run_service
        self.repository = repository
        self.source_provider = source_provider or UnavailableSourceProvider()
        self.llm_provider = llm_provider
        self.registry = registry or agent_service.registry
        self.stage_executor = StageExecutor(self.source_provider, self.llm_provider)
        self._lock = asyncio.Lock()
        self._tasks: set[asyncio.Task] = set()

    def enqueue(self, execution_id: str, project_id: str, user_id: str) -> None:
        """Schedule a queued execution without blocking the conversational turn."""
        task = asyncio.create_task(self.execute(execution_id, project_id, user_id))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    @staticmethod
    def _emit(state: AgentExecutionState, event_type: str, message: str, *, status: str | None = None) -> AgentExecutionEvent:
        timestamp = _now()
        event = AgentExecutionEvent(
            id=f"aevent-{uuid.uuid4().hex[:12]}",
            execution_id=state.id,
            type=event_type,
            timestamp=timestamp,
            message=message,
            status=status or state.status.value,
        )
        state.events.append(event)
        state.updated_at = timestamp
        return event

    async def list_executions(self, project_id: str, user_id: str) -> list[AgentExecutionDetail]:
        await self.workspace_service.get_project(project_id, user_id)
        states = await self.repository.list(project_id, user_id)
        return [state.detail() for state in states]

    async def get_execution(self, project_id: str, user_id: str, execution_id: str) -> AgentExecutionDetail:
        await self.workspace_service.get_project(project_id, user_id)
        state = await self.repository.get(execution_id, user_id, project_id)
        if state is None:
            raise MissingRun(execution_id)
        return state.detail()

    async def create_execution(
        self,
        project_id: str,
        user_id: str,
        key: str,
        payload: AgentExecutionCreate | None = None,
    ) -> AgentExecutionDetail:
        project = await self.workspace_service.get_project(project_id, user_id)
        org_id = project.organization_id
        agent_state = await self.agent_service.repository.get(org_id, key)
        if agent_state is None:
            from app.agent_builder.service import AgentNotFound

            raise AgentNotFound(key)
        config = agent_state.current.config
        if not config.enabled:
            from app.agent_builder.service import AgentPolicyError

            raise AgentPolicyError(f"Agent '{key}' is disabled.")

        budget = (payload.budget if payload and payload.budget else config.default_budget).model_copy(deep=True)
        builtin = builtin_for_template(config.template, self.registry)
        for field_name in _BUDGET_FIELDS:
            if getattr(budget, field_name) > getattr(config.max_budget, field_name):
                from app.agent_builder.service import AgentPolicyError

                raise AgentPolicyError(f"Execution budget '{field_name}' exceeds agent maxBudget.")
            if getattr(budget, field_name) > getattr(builtin.max_budget, field_name):
                from app.agent_builder.service import AgentPolicyError

                raise AgentPolicyError(f"Execution budget '{field_name}' exceeds template ceiling.")

        run_id = payload.input_run_id if payload else None
        if run_id is not None:
            try:
                run = await self.run_service.get_run(run_id, user_id, project_id)
            except MissingRun as error:
                raise AgentExecutionInputError(f"Run '{run_id}' is not linked to this project.") from error
            if run.status not in {RunStatus.COMPLETED, RunStatus.PARTIAL}:
                raise AgentExecutionInputError("Select a completed or partial research run as input.")
        elif config.template in _DOWNSTREAM_TEMPLATES:
            candidate = next(
                (
                    summary.id
                    for summary in await self.run_service.list_runs(user_id, project_id)
                    if summary.status in {RunStatus.COMPLETED, RunStatus.PARTIAL}
                ),
                None,
            )
            if candidate is None:
                raise AgentExecutionInputError(
                    "This template requires a completed or partial research run in this project; none is linked yet."
                )
            run_id = candidate
        else:
            try:
                ResearchService.require_intake(project.product_profile)
            except ResearchProfileIncomplete as error:
                raise AgentExecutionInputError(
                    "Complete the product profile before executing this agent: "
                    + ", ".join(error.missing_fields)
                    + ".",
                    missing_fields=error.missing_fields,
                ) from error

        timestamp = _now()
        objective = payload.clean_objective if payload else None
        execution_input = AgentExecutionInput(
            objective=objective,
            input_run_id=run_id,
            memory_scope=config.memory_scope,
            permissions=list(config.permissions),
            budget=budget,
        )
        state = AgentExecutionState(
            id=f"exec-{uuid.uuid4().hex[:12]}",
            project_id=project_id,
            owner_id=user_id,
            agent_key=config.key,
            agent_version_number=agent_state.current.version_number,
            template=config.template.value,
            status=AgentExecutionStatus.QUEUED,
            created_at=timestamp,
            updated_at=timestamp,
            input=execution_input,
        )
        self._emit(state, "execution.queued", f"Agent '{config.key}' queued for execution.")
        await self.repository.create(state)
        await self._audit(
            "agent.execution_queued", actor_user_id=user_id, target_type="agent_execution",
            target_id=state.id, project_id=project_id,
            details={"agent_key": config.key, "version": state.agent_version_number},
        )
        return state.detail()

    async def cancel_execution(self, project_id: str, user_id: str, execution_id: str) -> AgentExecutionDetail:
        await self.workspace_service.get_project(project_id, user_id)
        async with self._lock:
            state = await self.repository.get(execution_id, user_id, project_id)
            if state is None:
                raise MissingRun(execution_id)
            if state.status not in {AgentExecutionStatus.QUEUED, AgentExecutionStatus.RUNNING}:
                return state.detail()
            state.status = AgentExecutionStatus.CANCELLED
            state.completed_at = _now()
            self._emit(state, "execution.cancelled", "Agent execution cancelled.")
            await self.repository.save(state)
            await self._audit(
                "agent.execution_cancelled", actor_user_id=user_id, target_type="agent_execution",
                target_id=state.id, project_id=project_id,
            )
            return state.detail()

    async def execute(self, execution_id: str, project_id: str, user_id: str) -> None:
        async with self._lock:
            state = await self.repository.get(execution_id, user_id, project_id)
            if state is None or state.status != AgentExecutionStatus.QUEUED:
                return
            project = await self.workspace_service.get_project(project_id, user_id)
            org_id = project.organization_id
            agent_state = await self.agent_service.repository.get(org_id, state.agent_key)
            version = next(
                (item for item in agent_state.versions if item.version_number == state.agent_version_number),
                None,
            ) if agent_state is not None else None
            state.status = AgentExecutionStatus.RUNNING
            state.started_at = _now()
            self._emit(state, "execution.started", f"Running agent '{state.agent_key}' version {state.agent_version_number}.")
            await self.repository.save(state)

        try:
            if version is None:
                raise AgentExecutionInputError("The agent version for this execution is no longer available.")
            run_snapshot, exec_state = await self._prepare_inputs(project, state)
            permissions = set(state.input.permissions)
            audit = ToolAudit()
            source_proxy = PermittedSourceProvider(self.source_provider, permissions, audit)
            llm_proxy = PermittedLLMProvider(self.llm_provider, permissions, audit)
            objective = state.input.objective or version.config.description
            focus_terms = self._focus_terms(project, version.config.focus_terms, objective, state.input.memory_scope.value)
            budget_values = state.input.budget
            budget = AgentBudget(
                max_iterations=budget_values.max_iterations,
                max_queries=budget_values.max_queries,
                max_model_calls=budget_values.max_model_calls,
                max_sources=budget_values.max_sources,
                timeout_seconds=budget_values.timeout_seconds,
            )
            spec = ResearchTaskSpec(
                id="agent_execution",
                title=version.config.name,
                objective=objective[:1000],
                agent_key=version.config.key,
                template=version.config.template,
                focus=focus_terms,
                budget=budget_values,
                max_retries=0,
            )
            output = await asyncio.wait_for(
                self.stage_executor.execute(
                    run_snapshot,
                    spec,
                    budget,
                    exec_state,
                    source_provider=source_proxy,
                    llm_provider=llm_proxy,
                    focus_terms=focus_terms,
                ),
                timeout=budget.timeout_seconds,
            )
            self._merge_output(exec_state, output)
            result = AgentExecutionResult(
                sources=exec_state.sources,
                claims=exec_state.claims,
                evidence=exec_state.evidence,
                observations=exec_state.observations,
                themes=exec_state.themes,
                assessment=exec_state.assessment,
                report=exec_state.report,
                warnings=list(exec_state.warnings),
                tool_audit=ToolAuditRecord(calls=dict(audit.calls), denied=list(audit.denied)),
            )
            status = self._status_for_output(output, exec_state.warnings)
            warning = exec_state.warnings[0] if exec_state.warnings else None
        except asyncio.TimeoutError:
            status = AgentExecutionStatus.FAILED
            result = None
            warning = f"Agent execution exceeded its {state.input.budget.timeout_seconds:g}s timeout."
            audit = ToolAudit()
        except (AgentExecutionInputError, PermissionError, ValueError) as error:
            status = AgentExecutionStatus.FAILED
            result = None
            warning = str(error)
            audit = ToolAudit()
        except Exception as error:  # never leak stack traces or provider secrets
            status = AgentExecutionStatus.FAILED
            result = None
            warning = f"Agent execution failed: {type(error).__name__}."
            audit = ToolAudit()

        async with self._lock:
            current = await self.repository.get(execution_id, user_id, project_id)
            if current is None or current.status in TERMINAL_EXECUTION_STATUSES:
                return
            current.status = status
            current.completed_at = _now()
            current.warning = warning
            current.error_code = None if status in {
                AgentExecutionStatus.COMPLETED, AgentExecutionStatus.PARTIAL
            } else "execution_failed"
            if result is not None:
                current.result = result
                current.input.tool_audit = result.tool_audit
            elif hasattr(locals().get("audit"), "calls"):
                current.input.tool_audit = ToolAuditRecord(
                    calls=dict(audit.calls), denied=list(audit.denied)
                )
            self._emit(current, f"execution.{status.value}", warning or f"Agent execution {status.value}.")
            await self.repository.save(current)
            await self._audit(
                "agent.execution_finished", actor_role="system",
                target_type="agent_execution", target_id=current.id,
                project_id=project_id, details={"status": status.value, "warning": warning},
            )

    async def _prepare_inputs(
        self,
        project,
        state: AgentExecutionState,
    ) -> tuple[RunSnapshot, ExecutionState]:
        exec_state = ExecutionState()
        if state.input.input_run_id is not None:
            snapshot = await self.run_service.repository.get(state.input.input_run_id, state.owner_id)
            if snapshot is None:
                raise AgentExecutionInputError("The linked research run is no longer available.")
            if state.template not in {template.value for template in _DOWNSTREAM_TEMPLATES}:
                return snapshot, exec_state
            exec_state.sources = list(snapshot.sources)
            exec_state.claims = list(snapshot.claims)
            exec_state.evidence = list(snapshot.evidence)
            exec_state.observations = list(snapshot.competitor_observations)
            exec_state.themes = list(snapshot.voice_themes)
            exec_state.assessment = snapshot.assessment
            exec_state.report = snapshot.report
            exec_state.stage_outputs = {
                stage.name: StageOutput(name=stage.name, state=stage.state.value, warning=stage.warning)
                for stage in snapshot.stages
            }
            return snapshot, exec_state

        intake = ResearchService.require_intake(project.product_profile)
        timestamp = _now()
        proposal = RunService._propose_market(intake)
        snapshot = RunSnapshot(
            id=f"exec-{state.id}",
            owner_id=state.owner_id,
            intake=intake,
            created_at=timestamp,
            updated_at=timestamp,
            status=RunStatus.RUNNING,
            market_definition=proposal.category,
            proposed_market_definition=proposal,
            stages=[],
        )
        return snapshot, exec_state

    @staticmethod
    def _focus_terms(project, configured: list[str], objective: str, memory_scope: str) -> list[str]:
        terms = list(configured)
        if objective.strip():
            terms.append(objective.strip()[:120])
        if memory_scope == "project":
            profile = project.product_profile
            for value in (profile.product_name, profile.target_customer, profile.region, profile.additional_context):
                if value and value.strip():
                    terms.append(" ".join(value.split())[:120])
        seen: list[str] = []
        for term in terms:
            clean = " ".join(term.split())[:120]
            if clean and clean not in seen:
                seen.append(clean)
        return seen[:12]

    @staticmethod
    def _merge_output(state: ExecutionState, output: StageOutput) -> None:
        known_sources = {source.id for source in state.sources}
        for source in output.sources:
            if source.id not in known_sources:
                state.sources.append(source)
                known_sources.add(source.id)
        state.observations.extend(output.observations)
        state.themes.extend(output.themes)
        if output.claims:
            state.claims = output.claims
        if output.evidence:
            state.evidence = output.evidence
        if output.assessment is not None:
            state.assessment = output.assessment
        if output.report is not None:
            state.report = output.report
            state.report_available = True
        state.add_warning(output.warning)

    @staticmethod
    def _status_for_output(output: StageOutput, warnings: list[str]) -> AgentExecutionStatus:
        if output.state == StageState.FAILED.value:
            return AgentExecutionStatus.FAILED
        if output.state in {StageState.SKIPPED.value, StageState.PARTIAL.value} or warnings:
            return AgentExecutionStatus.PARTIAL
        return AgentExecutionStatus.COMPLETED


__all__ = ["AgentExecutionInputError", "AgentExecutionManager"]
