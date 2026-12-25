from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from uuid import uuid4

from app.audit.emitter import AuditEmitter
from app.domain.run_snapshot import STAGE_NAMES, RunSnapshot
from app.domain.run_state import InvalidTransition, transition
from app.infrastructure.repository import RunRepository
from app.orchestration.pipeline import PipelineResult
from app.research.schemas import (
    TERMINAL_TASK_STATUSES,
    ResearchPlan,
    ResearchRequest,
    ResearchRunDetail,
    ResearchRunSummary,
    ResearchTaskState,
    ResearchTaskStatus,
)
from app.schemas import (
    MarketDefinitionProposal,
    CoverageSnapshot,
    ProductIntake,
    ReportArtifact,
    RunDetail,
    RunEvent,
    RunStatus,
    RunSummary,
    RunWarning,
    StageSnapshot,
    StageState,
)


def now() -> datetime:
    return datetime.now(timezone.utc)


class MissingRun(Exception):
    pass


class MissingReport(Exception):
    pass


class RunService(AuditEmitter):
    def __init__(
        self,
        repository: RunRepository,
        *,
        event_notifier: Callable[[str], Awaitable[None]] | None = None,
        on_finished: Callable[[object, str], Awaitable[None]] | None = None,
    ) -> None:
        self.repository = repository
        self.event_notifier = event_notifier
        self.on_finished = on_finished
        # Guards read-modify-write mutations against interleaving when parallel
        # research tasks and a concurrent cancel request touch the same run.
        self._lock = asyncio.Lock()

    async def _notify(self, run_id: str) -> None:
        if self.event_notifier is not None:
            await self.event_notifier(run_id)

    async def create_planned_run(
        self,
        intake: ProductIntake,
        owner_id: str,
        *,
        project_id: str,
        conversation_id: str | None,
        request: ResearchRequest,
        plan: ResearchPlan,
    ) -> RunSummary:
        """Create a project-linked research draft awaiting market confirmation."""
        timestamp = now()
        proposal = self._propose_market(intake)
        run = RunSnapshot(
            id=f"run-{uuid4().hex[:12]}",
            owner_id=owner_id,
            intake=intake,
            created_at=timestamp,
            updated_at=timestamp,
            status=RunStatus.DRAFT,
            market_definition="Market definition proposed; confirmation required",
            proposed_market_definition=proposal,
            stages=[StageSnapshot(name=name, state=StageState.PENDING) for name in STAGE_NAMES],
            project_id=project_id,
            conversation_id=conversation_id,
            research_request=request,
            research_plan=plan,
            research_tasks=[
                ResearchTaskState(
                    task_id=spec.id,
                    agent_key=spec.agent_key,
                    template=spec.template,
                    status=ResearchTaskStatus.PENDING,
                )
                for spec in plan.tasks
            ],
        )
        await self.repository.create(run)
        await self._change_status(
            run,
            RunStatus.AWAITING_MARKET_CONFIRMATION,
            owner_id,
            "Market definition proposed; research plan ready for confirmation.",
        )
        await self._audit(
            "run.created", actor_user_id=owner_id, target_type="run", target_id=run.id,
            project_id=project_id, details={"origin": request.origin, "objective": request.objective},
        )
        return self._summary(run)

    async def create_run(self, intake: ProductIntake, owner_id: str) -> RunSummary:
        timestamp = now()
        proposal = self._propose_market(intake)
        run_id = f"run-{uuid4().hex[:12]}"
        run = RunSnapshot(
            id=run_id,
            owner_id=owner_id,
            intake=intake,
            created_at=timestamp,
            updated_at=timestamp,
            status=RunStatus.DRAFT,
            market_definition="Market definition proposed; confirmation required",
            proposed_market_definition=proposal,
            stages=[
                StageSnapshot(name=name, state=StageState.PENDING)
                for name in STAGE_NAMES
            ],
        )
        await self.repository.create(run)
        await self._change_status(run, RunStatus.AWAITING_MARKET_CONFIRMATION, owner_id, "Market definition proposed.")
        await self._audit(
            "run.created", actor_user_id=owner_id, target_type="run", target_id=run_id,
            details={"origin": "briefs"},
        )
        return self._summary(run)

    async def list_runs(self, owner_id: str, project_id: str | None = None) -> list[RunSummary]:
        runs = await self.repository.list(owner_id)
        if project_id is not None:
            runs = [run for run in runs if run.project_id == project_id]
        return [self._summary(run) for run in sorted(runs, key=lambda item: item.updated_at, reverse=True)]

    async def get_run(self, run_id: str, owner_id: str, project_id: str | None = None) -> RunDetail:
        run = await self._get(run_id, owner_id, project_id)
        return self._detail(run)

    async def get_report(self, run_id: str, owner_id: str, project_id: str | None = None) -> ReportArtifact:
        run = await self._get(run_id, owner_id, project_id)
        if run.report is None:
            raise MissingReport(run_id)
        return run.report

    async def ensure_plan(
        self,
        run_id: str,
        owner_id: str,
        plan: ResearchPlan,
        *,
        project_id: str | None = None,
    ) -> RunSnapshot:
        """Attach a deterministic plan and pending task rows for legacy /runs snapshots."""
        async with self._lock:
            run = await self._get(run_id, owner_id, project_id)
            if run.research_plan is None:
                run.research_plan = plan
            if not run.research_tasks:
                run.research_tasks = [
                    ResearchTaskState(
                        task_id=spec.id,
                        agent_key=spec.agent_key,
                        template=spec.template,
                        status=ResearchTaskStatus.PENDING,
                    )
                    for spec in plan.tasks
                ]
            run.updated_at = now()
            await self.repository.save(run)
            return run

    async def confirm_market_definition(
        self,
        run_id: str,
        owner_id: str,
        definition: MarketDefinitionProposal,
        *,
        project_id: str | None = None,
    ) -> RunSummary:
        async with self._lock:
            run = await self._get(run_id, owner_id, project_id)
            self._ensure_status(run, RunStatus.AWAITING_MARKET_CONFIRMATION)
            run.confirmed_market_definition = definition
            run.proposed_market_definition = definition
            run.market_definition = definition.category
            await self._change_status(run, RunStatus.QUEUED, owner_id, "Market definition confirmed; run queued.")
            await self._audit(
                "run.confirmed", actor_user_id=owner_id, target_type="run", target_id=run_id,
                project_id=project_id, details={"category": definition.category},
            )
            return self._summary(run)

    async def append_warning(self, run_id: str, owner_id: str, warning: RunWarning) -> None:
        async with self._lock:
            run = await self._get(run_id, owner_id)
            run.warnings.append(warning)
            run.updated_at = now()
            await self.repository.save(run)

    async def add_refinement(self, run_id: str, owner_id: str, message: str) -> RunEvent:
        """Record a user refinement on the run so it survives reloads and replays."""
        async with self._lock:
            run = await self._get(run_id, owner_id)
            timestamp = now()
            event = RunEvent(
                id=f"event-{uuid4().hex[:12]}",
                run_id=run.id,
                type="run.refinement",
                timestamp=timestamp,
                message=message.strip(),
                status="recorded",
                actor="user",
            )
            run.events.append(event)
            run.updated_at = timestamp
            await self.repository.save(run)
            return event

    async def retry_run(self, run_id: str, owner_id: str, *, project_id: str | None = None) -> RunSummary:
        """Re-queue a partial or failed run; the state machine enforces eligibility."""
        async with self._lock:
            run = await self._get(run_id, owner_id, project_id)
            if run.status not in {RunStatus.PARTIAL, RunStatus.FAILED}:
                raise InvalidTransition(run.status, RunStatus.QUEUED)
            # A retry starts the pipeline fresh: stage states reset so a re-run
            # reproduces the full flow rather than resuming mid-pipeline.
            for stage in run.stages:
                stage.state = StageState.PENDING
                stage.started_at = None
                stage.completed_at = None
                stage.warning = None
                stage.error_code = None
                stage.source_ids = []
                stage.claim_ids = []
                stage.evidence_ids = []
                stage.source_count = 0
                stage.claim_count = 0
                stage.evidence_count = 0
                stage.iterations = 0
                stage.query_count = 0
                stage.model_call_count = 0
                stage.usage = {}
                stage.coverage = None
                stage.budget_exhausted = False
                stage.observations = []
            for task in run.research_tasks:
                task.status = ResearchTaskStatus.PENDING
                task.attempts = 0
                task.started_at = None
                task.completed_at = None
                task.warning = None
                task.error_code = None
                task.source_count = 0
                task.claim_count = 0
                task.evidence_count = 0
                task.query_count = 0
                task.model_call_count = 0
                task.budget_exhausted = False
            await self._change_status(run, RunStatus.QUEUED, owner_id, "Run re-queued for a fresh research attempt.")
            await self._audit(
                "run.retried", actor_user_id=owner_id, target_type="run", target_id=run_id,
                project_id=project_id,
            )
            return self._summary(run)

    async def cancel_run(
        self,
        run_id: str,
        owner_id: str,
        *,
        project_id: str | None = None,
        reason: str = "Run cancelled.",
        actor: str = "user",
    ) -> RunSummary:
        """Cancel an awaiting, queued or running run and stop pending work."""
        async with self._lock:
            run = await self._get(run_id, owner_id, project_id)
            await self._change_status(run, RunStatus.CANCELLED, actor, reason)
            timestamp = now()
            for task in run.research_tasks:
                if task.status not in TERMINAL_TASK_STATUSES:
                    task.status = ResearchTaskStatus.CANCELLED
                    task.completed_at = timestamp
            for stage in run.stages:
                if stage.state not in {StageState.COMPLETED, StageState.SKIPPED, StageState.FAILED}:
                    stage.state = StageState.SKIPPED
                    stage.completed_at = timestamp
                    stage.warning = reason
            run.events.append(
                RunEvent(
                    id=f"event-{uuid4().hex[:12]}",
                    run_id=run.id,
                    type="run.cancelled",
                    timestamp=timestamp,
                    message=reason,
                    status=RunStatus.CANCELLED.value,
                    actor=actor,
                )
            )
            run.updated_at = timestamp
            await self.repository.save(run)
            await self._audit(
                "run.cancelled", actor_user_id=actor if actor != "system" else None,
                actor_role=actor, target_type="run", target_id=run_id,
                project_id=project_id, details={"reason": reason},
            )
            return self._summary(run)

    async def update_task_state(
        self,
        run_id: str,
        owner_id: str,
        task_id: str,
        *,
        status: ResearchTaskStatus,
        agent_key: str | None = None,
        attempts: int | None = None,
        warning: str | None = None,
        error_code: str | None = None,
        source_count: int | None = None,
        claim_count: int | None = None,
        evidence_count: int | None = None,
        query_count: int | None = None,
        model_call_count: int | None = None,
        budget_exhausted: bool | None = None,
        message: str | None = None,
        stage: str | None = None,
    ) -> ResearchTaskState | None:
        """Persist one task transition plus an ordered, cursor-friendly event."""
        async with self._lock:
            run = await self._get(run_id, owner_id)
            if run.status == RunStatus.CANCELLED:
                return None
            task = next((item for item in run.research_tasks if item.task_id == task_id), None)
            if task is None:
                return None
            timestamp = now()
            task.status = status
            if agent_key is not None:
                task.agent_key = agent_key
            if attempts is not None:
                task.attempts = attempts
            if status == ResearchTaskStatus.RUNNING and task.started_at is None:
                task.started_at = timestamp
            if status in TERMINAL_TASK_STATUSES:
                task.completed_at = timestamp
            for field_name, value in (
                ("warning", warning),
                ("error_code", error_code),
                ("source_count", source_count),
                ("claim_count", claim_count),
                ("evidence_count", evidence_count),
                ("query_count", query_count),
                ("model_call_count", model_call_count),
                ("budget_exhausted", budget_exhausted),
            ):
                if value is not None:
                    setattr(task, field_name, value)
            event = RunEvent(
                id=f"event-{uuid4().hex[:12]}",
                run_id=run.id,
                type=f"task.{status.value}",
                timestamp=timestamp,
                message=message or f"Task {task_id} {status.value}.",
                status=status.value,
                actor="system",
                stage=stage,
                task_id=task_id,
                agent_key=task.agent_key,
                source_count=task.source_count or None,
            )
            run.events.append(event)
            run.updated_at = timestamp
            await self.repository.save(run)
            await self._notify(run.id)
            return task.model_copy()

    async def record_research_event(
        self,
        run_id: str,
        owner_id: str,
        event_type: str,
        message: str,
        *,
        status: str = "info",
        stage: str | None = None,
        task_id: str | None = None,
        agent_key: str | None = None,
        actor: str = "system",
    ) -> RunEvent | None:
        async with self._lock:
            run = await self._get(run_id, owner_id)
            if run.status == RunStatus.CANCELLED and event_type.startswith("task."):
                return None
            timestamp = now()
            event = RunEvent(
                id=f"event-{uuid4().hex[:12]}",
                run_id=run.id,
                type=event_type,
                timestamp=timestamp,
                message=message,
                status=status,
                actor=actor,
                stage=stage,
                task_id=task_id,
                agent_key=agent_key,
            )
            run.events.append(event)
            run.updated_at = timestamp
            await self.repository.save(run)
            await self._notify(run.id)
            return event

    async def _change_status(self, run: RunSnapshot, target: RunStatus, actor: str, message: str) -> None:
        previous = run.status
        run.status = transition(previous, target)
        run.updated_at = now()
        run.events.append(
            RunEvent(
                id=f"event-{uuid4().hex[:12]}",
                run_id=run.id,
                type="run.status_changed",
                timestamp=run.updated_at,
                message=message,
                status=target.value,
                actor=actor,
            )
        )
        await self.repository.save(run)
        await self._notify(run.id)

    async def start_running(
        self, run_id: str, owner_id: str, *, project_id: str | None = None
    ) -> RunSnapshot:
        async with self._lock:
            run = await self._get(run_id, owner_id, project_id)
            await self._change_status(run, RunStatus.RUNNING, "system", "Research pipeline started.")
            for stage in run.stages:
                if stage.state == StageState.PENDING:
                    started_at = now()
                    stage.state = StageState.RUNNING
                    stage.started_at = started_at
                    run.events.append(
                        RunEvent(
                            id=f"event-{uuid4().hex[:12]}",
                            run_id=run.id,
                            type="stage.started",
                            timestamp=started_at,
                            message=f"{stage.name} stage started.",
                            status=stage.state.value,
                            actor="system",
                            stage=stage.name,
                        )
                    )
                    run.updated_at = started_at
                    await self.repository.save(run)
                    break
            return run

    async def fail_pipeline(
        self,
        run_id: str,
        owner_id: str,
        message: str,
        error_code: str = "pipeline_failed",
        *,
        project_id: str | None = None,
    ) -> RunSummary:
        async with self._lock:
            return await self._fail_pipeline_locked(run_id, owner_id, message, error_code, project_id)

    async def _fail_pipeline_locked(
        self,
        run_id: str,
        owner_id: str,
        message: str,
        error_code: str,
        project_id: str | None,
    ) -> RunSummary:
        run = await self._get(run_id, owner_id, project_id)
        if run.status in {RunStatus.CANCELLED, RunStatus.COMPLETED}:
            return self._summary(run)
        active_stage = next((stage for stage in run.stages if stage.state == StageState.RUNNING), None)
        if active_stage is not None:
            active_stage.state = StageState.FAILED
            active_stage.completed_at = now()
            active_stage.warning = message
            active_stage.error_code = error_code
            run.events.append(self._stage_event(run.id, active_stage.name, StageState.FAILED, message))
        if not any(warning.message == message for warning in run.warnings):
            run.warnings.append(RunWarning(stage=active_stage.name if active_stage else None, message=message))
        await self._change_status(run, RunStatus.FAILED, "system", message)
        await self._audit(
            "run.failed", target_type="run", target_id=run_id, project_id=project_id,
            actor_role="system", details={"message": message, "error_code": error_code},
        )
        if self.on_finished is not None:
            await self.on_finished(self._detail(run), run.owner_id)
        return self._summary(run)

    async def finish_pipeline(
        self,
        run_id: str,
        owner_id: str,
        result: PipelineResult,
        *,
        project_id: str | None = None,
    ) -> RunSummary:
        async with self._lock:
            return await self._finish_pipeline_locked(run_id, owner_id, result, project_id)

    async def _finish_pipeline_locked(
        self,
        run_id: str,
        owner_id: str,
        result: PipelineResult,
        project_id: str | None,
    ) -> RunSummary:
        run = await self._get(run_id, owner_id, project_id)
        if run.status in {RunStatus.CANCELLED, RunStatus.COMPLETED}:
            return self._summary(run)
        run.sources = result.sources
        run.claims = result.claims
        run.evidence = result.evidence
        run.competitor_observations = result.observations
        run.voice_themes = result.voice_themes
        run.evidence_count = len(run.evidence)
        run.report_available = result.report_available
        run.assessment = result.assessment
        run.report = result.report
        if run.assessment is not None:
            run.events.append(RunEvent(
                id=f"event-{uuid4().hex[:12]}",
                run_id=run.id,
                type="assessment.ready",
                timestamp=now(),
                message=f"Feasibility assessment ready with overall rating {run.assessment.overall_rating.value}.",
                status="completed",
                actor="system",
                stage="assessment",
            ))
        if run.report is not None:
            run.events.append(RunEvent(
                id=f"event-{uuid4().hex[:12]}",
                run_id=run.id,
                type="report.ready",
                timestamp=now(),
                message=f"Report artifact ready: {run.report.title}.",
                status="completed",
                actor="system",
                stage="report_generation",
            ))
        for warning in result.warnings:
            if warning and warning not in {item.message for item in run.warnings}:
                run.warnings.append(RunWarning(message=warning))
        stage_by_name = {stage.name: stage for stage in run.stages}
        output_names: set[str] = set()
        for output in result.stage_results:
            stage = stage_by_name.get(output.name)
            if stage is None:
                continue
            output_names.add(output.name)
            stage.state = StageState(output.state)
            stage.provider = output.provider
            stage.source_ids = [source.id for source in output.sources]
            stage.claim_ids = [claim.id for claim in output.claims]
            stage.evidence_ids = [evidence.id for evidence in output.evidence]
            stage.source_count = len(output.sources)
            stage.claim_count = len(output.claims)
            stage.evidence_count = len(output.evidence)
            stage.warning = output.warning
            stage.error_code = output.error_code
            stage.iterations = output.iterations
            stage.query_count = output.query_count
            stage.model_call_count = output.model_call_count
            stage.usage = output.usage
            stage.coverage = output.coverage
            stage.budget_exhausted = output.budget_exhausted
            stage.observations = output.observations
            if stage.state != StageState.SKIPPED:
                if stage.started_at is None:
                    stage.started_at = output.started_at or now()
                    run.events.append(self._stage_event(
                        run.id,
                        stage.name,
                        StageState.RUNNING,
                        f"{stage.name} stage started.",
                        timestamp=stage.started_at,
                    ))
                stage.completed_at = output.completed_at or now()
            run.events.append(self._stage_event(
                run.id,
                stage.name,
                stage.state,
                output.warning or f"{stage.name} stage {stage.state.value}.",
                timestamp=stage.completed_at,
                iteration=stage.iterations or None,
                query_count=stage.query_count,
                model_call_count=stage.model_call_count,
                source_count=stage.source_count,
                budget_exhausted=stage.budget_exhausted,
                coverage=stage.coverage,
            ))
        if result.outcome == "failed":
            active_stage = next((stage for stage in run.stages if stage.state == StageState.RUNNING), None)
            if active_stage is not None and active_stage.name not in output_names:
                failure_message = result.warning or "Pipeline returned a failed outcome."
                active_stage.state = StageState.FAILED
                active_stage.completed_at = now()
                active_stage.warning = failure_message
                active_stage.error_code = "pipeline_failed"
                run.events.append(self._stage_event(run.id, active_stage.name, StageState.FAILED, failure_message))
            target = RunStatus.FAILED
        elif result.outcome == "completed" and self._is_complete_result(result):
            target = RunStatus.COMPLETED
        else:
            target = RunStatus.PARTIAL
            if result.outcome == "completed":
                warning = "Pipeline reported completion before all required stages and artifacts were ready; marked partial."
                if warning not in {item.message for item in run.warnings}:
                    run.warnings.append(RunWarning(message=warning))
        await self._change_status(run, target, "system", f"Research pipeline {target.value}.")
        await self._audit(
            "run.finished", target_type="run", target_id=run_id, project_id=project_id,
            actor_role="system", details={"status": target.value},
        )
        if self.on_finished is not None:
            await self.on_finished(self._detail(run), run.owner_id)
        return self._summary(run)

    @staticmethod
    def _is_complete_result(result: PipelineResult) -> bool:
        stages = {stage.name: stage for stage in result.stage_results}
        if set(STAGE_NAMES) - stages.keys() or not result.report_available:
            return False
        return all(stage.state in {StageState.COMPLETED.value, StageState.SKIPPED.value} for stage in stages.values())

    @staticmethod
    def _stage_event(
        run_id: str,
        stage: str,
        state: StageState,
        message: str,
        timestamp: datetime | None = None,
        iteration: int | None = None,
        query_count: int | None = None,
        model_call_count: int | None = None,
        source_count: int | None = None,
        budget_exhausted: bool | None = None,
        coverage: CoverageSnapshot | None = None,
    ) -> RunEvent:
        return RunEvent(
            id=f"event-{uuid4().hex[:12]}",
            run_id=run_id,
            type=f"stage.{state.value}",
            timestamp=timestamp or now(),
            message=message,
            status=state.value,
            actor="system",
            stage=stage,
            iteration=iteration,
            query_count=query_count,
            model_call_count=model_call_count,
            source_count=source_count,
            budget_exhausted=budget_exhausted,
            coverage=coverage,
        )

    async def _get(self, run_id: str, owner_id: str, project_id: str | None = None) -> RunSnapshot:
        run = await self.repository.get(run_id, owner_id)
        if run is None or (project_id is not None and run.project_id != project_id):
            raise MissingRun(run_id)
        return run

    @staticmethod
    def _ensure_status(run: RunSnapshot, expected: RunStatus) -> None:
        if run.status != expected:
            raise InvalidTransition(run.status, expected)

    @staticmethod
    def _propose_market(intake: ProductIntake) -> MarketDefinitionProposal:
        category = f"{intake.product_name or 'Product'} market"
        included = (
            f"Products serving {intake.target_customer} in {intake.region}, priced between "
            f"{intake.price_range.currency} {intake.price_range.minimum:g} and {intake.price_range.maximum:g}."
        )
        excluded = "Enterprise-only offerings and markets outside the selected region."
        reasons = {competitor: "Provided by the user as a known competitor." for competitor in intake.competitors}
        return MarketDefinitionProposal(
            category=category,
            included_boundaries=included,
            excluded_boundaries=excluded,
            competitors=intake.competitors,
            competitor_reasons=reasons,
        )

    @staticmethod
    def _summary(run: RunSnapshot) -> ResearchRunSummary:
        return ResearchRunSummary(
            id=run.id,
            product_name=run.intake.product_name or "Untitled product idea",
            region=run.intake.region,
            market_definition=run.market_definition,
            created_at=run.created_at,
            updated_at=run.updated_at,
            status=run.status,
            evidence_count=run.evidence_count,
            source_count=len(run.sources),
            claim_count=len(run.claims),
            verified_claim_count=sum(1 for claim in run.claims if claim.verification_status.value == "verified"),
            report_available=run.report_available,
            warnings=run.warnings,
            proposed_market_definition=run.proposed_market_definition,
            confirmed_market_definition=run.confirmed_market_definition,
            project_id=run.project_id,
            conversation_id=run.conversation_id,
            research_request=run.research_request,
            research_plan=run.research_plan,
            research_tasks=run.research_tasks,
        )

    @staticmethod
    def _detail(run: RunSnapshot) -> ResearchRunDetail:
        summary = RunService._summary(run)
        return ResearchRunDetail(
            **summary.model_dump(),
            stages=run.stages,
            intake=run.intake,
            sources=run.sources,
            claims=run.claims,
            evidence=run.evidence,
            competitor_observations=run.competitor_observations,
            voice_themes=run.voice_themes,
            assessment=run.assessment,
            report=run.report,
        )
