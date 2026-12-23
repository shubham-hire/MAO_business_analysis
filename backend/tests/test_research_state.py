"""Unit and integration tests for Milestone 2 run state, persistence and guards."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.domain.run_service import MissingRun, RunService
from app.domain.run_snapshot import RunSnapshot
from app.domain.run_state import InvalidTransition, transition
from app.infrastructure.sqlite_repository import SqliteRunRepository, dump_run, load_run
from app.orchestration.pipeline import PipelineResult
from app.research.planner import deterministic_plan
from app.research.schemas import ResearchRequest, ResearchTaskStatus
from app.schemas import ProductIntake, RunEvent, RunStatus, StageState


def intake() -> ProductIntake:
    return ProductIntake.model_validate({
        "productName": "Local delivery marketplace",
        "productDescription": "A delivery marketplace for independent local stores.",
        "targetCustomer": "Independent retailers",
        "region": "India",
        "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
    })


def plan_for(objective: str = "Research pricing in India"):
    now = datetime.now(timezone.utc)
    return deterministic_plan(
        RunSnapshot("tmp", "user-1", intake(), now, now, RunStatus.DRAFT, "Market"),
        objective,
    )


@pytest.mark.parametrize("current", [
    RunStatus.DRAFT,
    RunStatus.AWAITING_MARKET_CONFIRMATION,
    RunStatus.QUEUED,
    RunStatus.RUNNING,
])
def test_cancellation_is_allowed_before_terminal_states(current: RunStatus) -> None:
    assert transition(current, RunStatus.CANCELLED) is RunStatus.CANCELLED


@pytest.mark.parametrize("current", [RunStatus.COMPLETED, RunStatus.CANCELLED])
def test_terminal_runs_cannot_be_cancelled_or_retried(current: RunStatus) -> None:
    with pytest.raises(InvalidTransition):
        transition(current, RunStatus.CANCELLED)
    with pytest.raises(InvalidTransition):
        transition(current, RunStatus.QUEUED)


def test_run_event_optional_task_fields_and_extra_forbid() -> None:
    event = RunEvent(
        id="event-1",
        run_id="run-1",
        type="task.running",
        timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
        message="Task started.",
        status="running",
        actor="system",
        task_id="market",
        agent_key="market_specialist",
    )
    assert event.model_dump(by_alias=True)["taskId"] == "market"
    assert event.agent_key == "market_specialist"
    with pytest.raises(ValidationError):
        RunEvent.model_validate({**event.model_dump(), "unexpected": True})


@pytest.mark.asyncio
async def test_planned_run_snapshot_round_trips_and_legacy_rows_still_load(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path}/research.db"
    repository = SqliteRunRepository(database_url)
    service = RunService(repository)
    created = await service.create_planned_run(
        intake(),
        "user-1",
        project_id="proj-1",
        conversation_id="conv-1",
        request=ResearchRequest(objective="  Research pricing in India  ", origin="chat"),
        plan=plan_for(),
    )
    assert created.status == RunStatus.AWAITING_MARKET_CONFIRMATION

    loaded = await service.get_run(created.id, "user-1", "proj-1")
    assert loaded.status == RunStatus.AWAITING_MARKET_CONFIRMATION
    assert [task.status for task in loaded.research_tasks] == [ResearchTaskStatus.PENDING] * 7

    with pytest.raises(MissingRun):
        await service.get_run(created.id, "user-1", "proj-other")
    with pytest.raises(MissingRun):
        await service.get_run(created.id, "user-2", "proj-1")

    # Legacy snapshot JSON without any Milestone 2 fields loads with defaults.
    legacy = {
        "id": "run-legacy",
        "owner_id": "user-1",
        "intake": intake().model_dump(mode="json"),
        "created_at": "2026-01-01T00:00:00+00:00",
        "updated_at": "2026-01-01T00:00:00+00:00",
        "status": "completed",
        "market_definition": "Local delivery market",
        "proposed_market_definition": None,
        "confirmed_market_definition": None,
        "evidence_count": 0,
        "report_available": False,
        "warnings": [],
        "stages": [],
        "events": [],
        "sources": [],
        "claims": [],
        "evidence": [],
        "competitor_observations": [],
        "voice_themes": [],
        "assessment": None,
        "report": None,
    }
    snapshot = load_run(json.dumps(legacy))
    assert snapshot.project_id is None
    assert snapshot.conversation_id is None
    assert snapshot.research_request is None
    assert snapshot.research_plan is None
    assert snapshot.research_tasks == []
    assert "project_id" in json.loads(dump_run(snapshot))

    # A fresh repository instance reads the persisted project-linked snapshot and events.
    restarted = RunService(SqliteRunRepository(database_url))
    detail = await restarted.get_run(created.id, "user-1", "proj-1")
    assert detail.research_plan is not None and len(detail.research_plan.tasks) == 7
    assert detail.research_request is not None and detail.research_request.origin == "chat"
    assert len(detail.research_tasks) == 7
    events = await restarted.repository.events(created.id, "user-1")
    assert events is not None and any(event.type == "run.status_changed" for event in events)


@pytest.mark.asyncio
async def test_project_scoped_listing_and_task_state_events() -> None:
    repository = SqliteRunRepository("sqlite:///:memory:")
    service = RunService(repository)
    first = await service.create_planned_run(
        intake(), "user-1", project_id="proj-1", conversation_id=None,
        request=ResearchRequest(objective="Research pricing in India"),
        plan=plan_for(),
    )
    await service.create_planned_run(
        intake(), "user-1", project_id="proj-2", conversation_id=None,
        request=ResearchRequest(objective="Research customer demand"),
        plan=plan_for("Research customer demand"),
    )
    assert [item.id for item in await service.list_runs("user-1", "proj-1")] == [first.id]
    assert len(await service.list_runs("user-1")) == 2
    assert await service.list_runs("user-2", "proj-1") == []

    task = await service.update_task_state(
        first.id, "user-1", "market", status=ResearchTaskStatus.RUNNING,
        agent_key="market_specialist", attempts=1, message="Market research started.",
    )
    assert task is not None and task.started_at is not None
    task = await service.update_task_state(
        first.id, "user-1", "market", status=ResearchTaskStatus.COMPLETED,
        source_count=3, query_count=2, budget_exhausted=False,
    )
    assert task is not None and task.completed_at is not None and task.source_count == 3
    event = await service.record_research_event(
        first.id, "user-1", "task.log", "Market sources retained.",
        task_id="market", agent_key="market_specialist",
    )
    assert event is not None and event.task_id == "market"

    events = await repository.events(first.id, "user-1")
    assert events is not None
    assert [item.type for item in events][-3:] == ["task.running", "task.completed", "task.log"]
    assert events[-1].agent_key == "market_specialist"


@pytest.mark.asyncio
async def test_cancel_run_stops_tasks_and_blocks_late_completion() -> None:
    repository = SqliteRunRepository("sqlite:///:memory:")
    service = RunService(repository)
    created = await service.create_planned_run(
        intake(), "user-1", project_id="proj-1", conversation_id="conv-1",
        request=ResearchRequest(objective="Research pricing in India"),
        plan=plan_for(),
    )
    await service.confirm_market_definition(
        created.id, "user-1", service._propose_market(intake()), project_id="proj-1"
    )
    running = await service.start_running(created.id, "user-1", project_id="proj-1")
    assert running.status == RunStatus.RUNNING
    await service.update_task_state(created.id, "user-1", "market", status=ResearchTaskStatus.RUNNING)

    cancelled = await service.cancel_run(created.id, "user-1", project_id="proj-1", reason="User cancelled.")
    assert cancelled.status == RunStatus.CANCELLED
    detail = await service.get_run(created.id, "user-1", "proj-1")
    assert all(task.status == ResearchTaskStatus.CANCELLED for task in detail.research_tasks)
    assert all(stage.state == StageState.SKIPPED for stage in detail.stages)
    assert any(event.type == "run.cancelled" for event in (await repository.events(created.id, "user-1")))

    assert await service.update_task_state(
        created.id, "user-1", "market", status=ResearchTaskStatus.COMPLETED
    ) is None
    assert await service.record_research_event(
        created.id, "user-1", "task.log", "Late event."
    ) is None
    late = await service.finish_pipeline(
        created.id, "user-1", PipelineResult(outcome="completed"), project_id="proj-1"
    )
    assert late.status == RunStatus.CANCELLED
    unchanged = await service.get_run(created.id, "user-1", "proj-1")
    assert unchanged.report_available is False
    assert all(stage.state == StageState.SKIPPED for stage in unchanged.stages)
    with pytest.raises(InvalidTransition):
        await service.cancel_run(created.id, "user-1", project_id="proj-1")


@pytest.mark.asyncio
async def test_retry_run_resets_research_tasks() -> None:
    service = RunService(SqliteRunRepository("sqlite:///:memory:"))
    created = await service.create_planned_run(
        intake(), "user-1", project_id="proj-1", conversation_id=None,
        request=ResearchRequest(objective="Research pricing in India"),
        plan=plan_for(),
    )
    await service.confirm_market_definition(
        created.id, "user-1", service._propose_market(intake()), project_id="proj-1"
    )
    await service.start_running(created.id, "user-1", project_id="proj-1")
    await service.update_task_state(
        created.id, "user-1", "market", status=ResearchTaskStatus.FAILED,
        attempts=1, error_code="market_failed", source_count=4,
    )
    await service.fail_pipeline(created.id, "user-1", "Pipeline failed.", project_id="proj-1")

    retried = await service.retry_run(created.id, "user-1", project_id="proj-1")
    assert retried.status == RunStatus.QUEUED
    detail = await service.get_run(created.id, "user-1", "proj-1")
    assert all(task.status == ResearchTaskStatus.PENDING and task.attempts == 0 for task in detail.research_tasks)
    assert all(stage.state == StageState.PENDING for stage in detail.stages)
