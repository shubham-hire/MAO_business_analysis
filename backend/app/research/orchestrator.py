"""Dependency-aware, bounded execution of a validated research plan.

Tasks in each topological batch run concurrently using the existing registered
specialist agents and deterministic downstream stages. Every task transition is
persisted as an ordered event; cancellation is checked before each batch and
before final artifact publication.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.agents.contracts import AgentBudget
from app.domain.run_service import MissingRun, RunService
from app.domain.run_snapshot import STAGE_NAMES, RunSnapshot
from app.orchestration.pipeline import PipelineResult
from app.orchestration.stages import StageOutput
from app.providers.offline import UnavailableSourceProvider
from app.providers.protocols import LLMProvider, SourceProvider
from app.research.execution import ExecutionState, StageExecutor
from app.research.planner import deterministic_plan, task_batches
from app.research.registry import AgentRegistry
from app.research.schemas import (
    TEMPLATE_STAGE,
    ResearchTaskSpec,
    ResearchTaskStatus,
)
from app.schemas import RunStatus, StageState

_logger = logging.getLogger(__name__)

TERMINAL_STATUSES = {RunStatus.COMPLETED, RunStatus.PARTIAL, RunStatus.FAILED, RunStatus.CANCELLED}
_ExecutionState = ExecutionState


class TaskCancelled(Exception):
    """Raised when a run was cancelled while a task was scheduled."""


class ResearchOrchestrator:
    def __init__(
        self,
        service: RunService,
        *,
        source_provider: SourceProvider | None = None,
        llm_provider: LLMProvider | None = None,
        registry: AgentRegistry | None = None,
    ) -> None:
        self.service = service
        self.source_provider = source_provider or UnavailableSourceProvider()
        self.llm_provider = llm_provider
        self.registry = registry or AgentRegistry()
        self.stage_executor = StageExecutor(self.source_provider, self.llm_provider)

    async def run(self, run_id: str, owner_id: str, *, project_id: str | None = None) -> None:
        try:
            snapshot = await self.service._get(run_id, owner_id, project_id)
            if snapshot.status in TERMINAL_STATUSES:
                return
            if snapshot.status == RunStatus.QUEUED:
                snapshot = await self.service.start_running(run_id, owner_id, project_id=project_id)
        except MissingRun:
            return

        try:
            plan = snapshot.research_plan or deterministic_plan(
                snapshot,
                snapshot.research_request.objective if snapshot.research_request else "Research this product idea",
            )
            self.registry.validate_plan(plan)
            if snapshot.research_plan is None or not snapshot.research_tasks:
                snapshot = await self.service.ensure_plan(run_id, owner_id, plan, project_id=project_id)
            batches = task_batches(plan)
            state = _ExecutionState()

            for batch in batches:
                if await self._is_cancelled(run_id, owner_id, project_id):
                    return
                await self._run_batch(snapshot, plan, batch, state, run_id, owner_id, project_id)
                if await self._is_cancelled(run_id, owner_id, project_id):
                    return

            result = self._pipeline_result(state)
            await self.service.finish_pipeline(run_id, owner_id, result, project_id=project_id)
        except (TaskCancelled, asyncio.CancelledError):
            return
        except Exception as error:
            _logger.warning("Research orchestration failed (%s).", type(error).__name__)
            await self.service.fail_pipeline(
                run_id,
                owner_id,
                message=f"Research orchestration failed: {type(error).__name__}.",
                project_id=project_id,
            )

    async def _is_cancelled(self, run_id: str, owner_id: str, project_id: str | None) -> bool:
        try:
            current = await self.service._get(run_id, owner_id, project_id)
        except MissingRun:
            return True
        return current.status == RunStatus.CANCELLED

    async def _run_batch(
        self,
        snapshot: RunSnapshot,
        plan: object,
        batch: list[ResearchTaskSpec],
        state: _ExecutionState,
        run_id: str,
        owner_id: str,
        project_id: str | None,
    ) -> None:
        results = await asyncio.gather(
            *(
                self._run_task(snapshot, spec, state, run_id, owner_id, project_id)
                for spec in batch
            ),
            return_exceptions=True,
        )
        # Merge batch results in deterministic plan order so evidence ordering is stable.
        for spec, result in zip(batch, results, strict=True):
            if isinstance(result, (TaskCancelled, asyncio.CancelledError)):
                raise TaskCancelled()
            if isinstance(result, Exception):
                state.add_warning(f"Task {spec.id} failed: {type(result).__name__}.")
                continue
            if isinstance(result, StageOutput):
                state.stage_outputs[result.name] = result
                self._merge_output(state, result)

    async def _run_task(
        self,
        snapshot: RunSnapshot,
        spec: ResearchTaskSpec,
        state: _ExecutionState,
        run_id: str,
        owner_id: str,
        project_id: str | None,
    ) -> StageOutput:
        definition = self.registry.validate_task(spec)
        budget = self.registry.agent_budget(spec)
        stage = TEMPLATE_STAGE[spec.template]
        max_attempts = 1 + min(spec.max_retries, definition.max_task_retries)
        last_error: str | None = None
        last_code: str | None = None
        last_output: StageOutput | None = None

        for attempt in range(1, max_attempts + 1):
            if await self._is_cancelled(run_id, owner_id, project_id):
                raise TaskCancelled()
            updated = await self.service.update_task_state(
                run_id,
                owner_id,
                spec.id,
                status=ResearchTaskStatus.RUNNING,
                agent_key=definition.key,
                attempts=attempt,
                warning=None,
                error_code=None,
                message=f"{spec.title}: attempt {attempt} started.",
                stage=stage,
            )
            if updated is None:
                raise TaskCancelled()
            try:
                output = await asyncio.wait_for(
                    self._execute_template(snapshot, spec, budget, state),
                    timeout=budget.timeout_seconds,
                )
            except (asyncio.TimeoutError, TaskCancelled):
                raise
            except Exception as error:
                last_error = f"{spec.title} failed: {type(error).__name__}."
                last_code = f"{spec.template.value}_failed"
                _logger.warning("Research task %s failed (%s).", spec.id, type(error).__name__)
                continue

            status = (
                ResearchTaskStatus.COMPLETED if output.state == StageState.COMPLETED.value
                else ResearchTaskStatus.FAILED if output.state == StageState.FAILED.value
                else ResearchTaskStatus.PARTIAL
            )
            await self.service.update_task_state(
                run_id,
                owner_id,
                spec.id,
                status=status,
                agent_key=definition.key,
                attempts=attempt,
                warning=output.warning,
                error_code=output.error_code,
                source_count=len(output.sources),
                claim_count=len(output.claims),
                evidence_count=len(output.evidence),
                query_count=output.query_count,
                model_call_count=output.model_call_count,
                budget_exhausted=output.budget_exhausted,
                message=output.warning or f"{spec.title} {status.value}.",
                stage=stage,
            )
            # Retry hard failures and transient provider/search errors; a mere
            # coverage gap (e.g. market_research_incomplete) is an honest partial
            # result, not a retryable failure.
            if self._is_retryable(output):
                last_output = output
                last_error = output.warning or last_error
                last_code = output.error_code or last_code
                continue
            return output

        if await self._is_cancelled(run_id, owner_id, project_id):
            raise TaskCancelled()
        if last_output is not None and not self._is_retryable(last_output):
            return last_output
        await self.service.update_task_state(
            run_id,
            owner_id,
            spec.id,
            status=ResearchTaskStatus.FAILED,
            agent_key=definition.key,
            attempts=max_attempts,
            warning=last_error or f"{spec.title} failed.",
            error_code=last_code,
            message=last_error or f"{spec.title} failed.",
            stage=stage,
        )
        state.add_warning(last_error or f"{spec.title} failed.")
        return last_output or StageOutput(name=stage, state="failed", warning=last_error, error_code=last_code)

    @staticmethod
    def _is_retryable(output: StageOutput) -> bool:
        if output.state == StageState.FAILED.value:
            return True
        code = (output.error_code or "").lower()
        return output.state == StageState.PARTIAL.value and any(
            token in code for token in ("timeout", "failed", "empty", "unavailable", "down")
        )

    async def _execute_template(
        self,
        run: RunSnapshot,
        spec: ResearchTaskSpec,
        budget: AgentBudget,
        state: _ExecutionState,
    ) -> StageOutput:
        return await self.stage_executor.execute(run, spec, budget, state)

    @staticmethod
    def _merge_output(state: _ExecutionState, output: StageOutput) -> None:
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
    def _pipeline_result(state: _ExecutionState) -> PipelineResult:
        stage_results = [
            state.stage_outputs.get(name)
            or StageOutput(name=name, state="skipped", warning="Stage was not executed.")
            for name in STAGE_NAMES
        ]
        outcome: Any = "partial"
        if any(stage.state == StageState.FAILED.value for stage in stage_results):
            outcome = "failed"
        elif state.report_available and all(
            stage.state in {StageState.COMPLETED.value, StageState.SKIPPED.value}
            for stage in stage_results
        ):
            outcome = "completed"
        return PipelineResult(
            outcome=outcome,
            stage_results=stage_results,
            sources=state.sources,
            claims=state.claims,
            evidence=state.evidence,
            observations=state.observations,
            voice_themes=state.themes,
            assessment=state.assessment,
            report=state.report,
            warnings=list(state.warnings),
            report_available=state.report_available,
        )
