"""Unit and integration tests for Milestone 2 orchestrator, service and HTTP/SSE routes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.run_service import RunService
from app.domain.run_snapshot import STAGE_NAMES, RunSnapshot
from app.infrastructure.sqlite_repository import SqliteRunRepository
from app.main import create_app
from app.providers.offline import StaticFixtureSourceProvider, fixture_source
from app.providers.protocols import ProviderResponse
from app.research.orchestrator import ResearchOrchestrator
from app.research.planner import deterministic_plan
from app.research.registry import AgentRegistry
from app.research.schemas import ResearchDraftCreate, ResearchRequest, ResearchTaskStatus
from app.research.service import ResearchProfileIncomplete, ResearchService
from app.schemas import ProductIntake, RunStatus
from app.workspace.repository import SqlWorkspaceRepository
from app.workspace.service import WorkspaceService


INTAKE = {
    "productName": "Local delivery marketplace",
    "productDescription": "A delivery marketplace for independent local stores.",
    "targetCustomer": "Independent retailers",
    "region": "India",
    "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
    "competitors": ["Store A"],
}


class FlakyFixtureSourceProvider:
    """Fails on the first market-stage collection, then succeeds."""

    def __init__(self, sources: list[Any]) -> None:
        self.sources = sources
        self.market_calls = 0

    async def collect(self, _run: RunSnapshot, stage: str) -> ProviderResponse:
        if stage == "market_statistics":
            self.market_calls += 1
        if stage == "market_statistics" and self.market_calls == 1:
            return ProviderResponse(
                status="failed",
                provider="flaky_fixture",
                value=None,
                warning="Temporary provider error.",
                error_code="fixture_down",
            )
        return ProviderResponse(status="available", provider="offline_fixture", value=list(self.sources))


def make_client(database_url: str) -> TestClient:
    settings = Settings.from_env({
        "DATABASE_URL": database_url,
        "AUTH_SECRET": "integration-test-secret-integration-test-secret",
        "AUTH_TOKEN_HOURS": "24",
    })
    return TestClient(create_app(settings=settings))


def register(client: TestClient, email: str = "founder@example.com") -> dict[str, str]:
    response = client.post("/auth/register", json={"email": email, "password": "password123"})
    if response.status_code == 409:
        response = client.post("/auth/login", json={"email": email, "password": "password123"})
    assert response.status_code in {201, 200}, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def project_payload(name: str = "Local delivery marketplace") -> dict:
    return {
        "name": name,
        "productProfile": {
            "productName": "Local delivery marketplace",
            "productDescription": "A delivery marketplace for independent local stores.",
            "targetCustomer": "Independent retailers",
            "region": "India",
            "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
            "competitors": ["Store A"],
        },
    }


@pytest.mark.asyncio
async def test_orchestrator_executes_validated_plan_with_ordered_task_events() -> None:
    repository = SqliteRunRepository("sqlite:///:memory:")
    service = RunService(repository)
    intake = ProductIntake.model_validate(INTAKE)
    now = datetime.now(timezone.utc)
    source = fixture_source("Offline market note", "Independent retailers reported repeat delivery demand.")
    plan = deterministic_plan(
        RunSnapshot("tmp", "user-1", intake, now, now, RunStatus.DRAFT, "Local delivery market"),
        "Research pricing in India",
    )
    created = await service.create_planned_run(
        intake, "user-1", project_id="proj-1", conversation_id=None,
        request=ResearchRequest(objective="Research pricing in India"), plan=plan,
    )
    await service.confirm_market_definition(
        created.id, "user-1", service._propose_market(intake), project_id="proj-1"
    )
    orchestrator = ResearchOrchestrator(
        service,
        source_provider=StaticFixtureSourceProvider([source]),
        registry=AgentRegistry(),
    )
    await orchestrator.run(created.id, "user-1", project_id="proj-1")

    detail = await service.get_run(created.id, "user-1", "proj-1")
    assert detail.status in {RunStatus.COMPLETED, RunStatus.PARTIAL}
    assert detail.report_available is True
    assert [stage.name for stage in detail.stages] == list(STAGE_NAMES)
    assert all(stage.state != "pending" for stage in detail.stages)
    assert all(task.status in {
        ResearchTaskStatus.COMPLETED, ResearchTaskStatus.PARTIAL, ResearchTaskStatus.SKIPPED
    } for task in detail.research_tasks)
    assert detail.claims and detail.claims[0].verification_status.value == "verified"
    assert detail.evidence and detail.evidence[0].excerpt in source.stored_text

    events = await repository.events(created.id, "user-1")
    assert events is not None
    types = [event.type for event in events]
    assert types.count("task.running") == 7
    assert "assessment.ready" in types and "report.ready" in types
    task_events = [event for event in events if event.task_id is not None]
    assert task_events and all(event.agent_key for event in task_events)
    cursor = events[3].id
    tail = await repository.events(created.id, "user-1", cursor)
    assert [event.id for event in tail] == [event.id for event in events[4:]]


@pytest.mark.asyncio
async def test_orchestrator_retries_failed_task_and_respects_budgets() -> None:
    repository = SqliteRunRepository("sqlite:///:memory:")
    service = RunService(repository)
    intake = ProductIntake.model_validate(INTAKE)
    now = datetime.now(timezone.utc)
    source = fixture_source("Offline market note", "Independent retailers reported repeat delivery demand.")
    plan = deterministic_plan(
        RunSnapshot("tmp", "user-1", intake, now, now, RunStatus.DRAFT, "Local delivery market"),
        "Research pricing in India",
    )
    market = next(task for task in plan.tasks if task.id == "market")
    retry_plan = plan.model_copy(update={
        "tasks": [task.model_copy(update={"max_retries": 1}) if task.id == "market" else task for task in plan.tasks]
    })
    created = await service.create_planned_run(
        intake, "user-1", project_id="proj-1", conversation_id=None,
        request=ResearchRequest(objective="Research pricing in India"), plan=retry_plan,
    )
    await service.confirm_market_definition(
        created.id, "user-1", service._propose_market(intake), project_id="proj-1"
    )
    provider = FlakyFixtureSourceProvider([source])
    orchestrator = ResearchOrchestrator(service, source_provider=provider, registry=AgentRegistry())
    await orchestrator.run(created.id, "user-1", project_id="proj-1")

    detail = await service.get_run(created.id, "user-1", "proj-1")
    market_state = next(task for task in detail.research_tasks if task.task_id == "market")
    assert market_state.attempts == 2
    assert market_state.status.value == "partial"
    assert market.budget is None  # deterministic plan uses registered defaults


@pytest.mark.asyncio
async def test_research_service_preflight_and_intake_conversion() -> None:
    from app.workspace.schemas import ProductProfile

    with pytest.raises(ResearchProfileIncomplete) as error:
        ResearchService.require_intake(ProductProfile())
    assert error.value.missing_fields == [
        "productDescription", "targetCustomer", "region", "priceRange",
    ]
    profile = ProductProfile.model_validate(INTAKE)
    intake = ResearchService.require_intake(profile)
    assert intake.product_name == "Local delivery marketplace"
    assert intake.price_range.currency == "INR"


@pytest.mark.asyncio
async def test_orchestrator_stops_on_cancellation_before_later_batches() -> None:
    repository = SqliteRunRepository("sqlite:///:memory:")
    service = RunService(repository)
    intake = ProductIntake.model_validate(INTAKE)
    now = datetime.now(timezone.utc)
    plan = deterministic_plan(
        RunSnapshot("tmp", "user-1", intake, now, now, RunStatus.DRAFT, "Local delivery market"),
        "Research pricing in India",
    )
    created = await service.create_planned_run(
        intake, "user-1", project_id="proj-1", conversation_id=None,
        request=ResearchRequest(objective="Research pricing in India"), plan=plan,
    )

    class CancellingSourceProvider(StaticFixtureSourceProvider):
        def __init__(self, sources, service, run_id):
            super().__init__(sources)
            self.service = service
            self.run_id = run_id

        async def collect(self, run, stage):
            if stage == "market_statistics":
                await self.service.cancel_run(self.run_id, "user-1", project_id="proj-1")
            return await super().collect(run, stage)

    await service.confirm_market_definition(
        created.id, "user-1", service._propose_market(intake), project_id="proj-1"
    )
    orchestrator = ResearchOrchestrator(
        service,
        source_provider=CancellingSourceProvider(
            [fixture_source("Offline market note", "Independent retailers reported repeat delivery demand.")],
            service,
            created.id,
        ),
    )
    await orchestrator.run(created.id, "user-1", project_id="proj-1")
    detail = await service.get_run(created.id, "user-1", "proj-1")
    assert detail.status == RunStatus.CANCELLED
    assert detail.report_available is False


def test_research_http_lifecycle_sse_and_tenant_isolation(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path}/research_api.db"
    client = make_client(database_url)
    headers = register(client)
    other_headers = register(client, "other@example.com")

    minimal = client.post("/projects", json={"name": "Empty"}, headers=headers).json()
    missing = client.post(
        f"/projects/{minimal['id']}/research", json={}, headers=headers
    )
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "research_profile_incomplete"
    assert set(missing.json()["error"]["details"]["missingFields"]) == {
        "productDescription", "targetCustomer", "region", "priceRange",
    }

    created = client.post("/projects", json=project_payload(), headers=headers).json()
    project_id = created["id"]
    conversation = client.post(f"/projects/{project_id}/conversations", json={}, headers=headers).json()
    conversation_id = conversation["id"]

    draft = client.post(
        f"/projects/{project_id}/research",
        json={"objective": "  Research pricing in India  ", "conversationId": conversation_id},
        headers=headers,
    )
    assert draft.status_code == 201, draft.text
    body = draft.json()
    run_id = body["id"]
    assert body["status"] == "awaiting_market_confirmation"
    assert body["projectId"] == project_id
    assert body["conversationId"] == conversation_id
    assert body["researchRequest"]["objective"] == "Research pricing in India"
    assert len(body["researchPlan"]["tasks"]) == 7
    assert len(body["researchTasks"]) == 7

    listed = client.get(f"/projects/{project_id}/research", headers=headers).json()
    assert [item["id"] for item in listed] == [run_id]
    detail = client.get(f"/projects/{project_id}/research/{run_id}", headers=headers).json()
    assert detail["researchPlan"]["planner"] == "deterministic"

    # Tenant isolation and foreign-project 404s on every research endpoint.
    research_paths = [
        ("GET", f"/projects/{project_id}/research", None),
        ("POST", f"/projects/{project_id}/research", {}),
        ("GET", f"/projects/{project_id}/research/{run_id}", None),
        ("POST", f"/projects/{project_id}/research/{run_id}/confirm", {}),
        ("POST", f"/projects/{project_id}/research/{run_id}/cancel", None),
        ("POST", f"/projects/{project_id}/research/{run_id}/retry", None),
        ("GET", f"/projects/{project_id}/research/{run_id}/events", None),
        ("GET", f"/projects/{project_id}/research/{run_id}/events/stream", None),
    ]
    for method, path, payload in research_paths:
        forbidden = client.request(method, path, json=payload, headers=other_headers)
        assert forbidden.status_code == 404, (method, path)
    foreign = client.get(f"/projects/{minimal['id']}/research/{run_id}", headers=headers)
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "run_not_found"

    # Cancel from awaiting confirmation, then confirm/retry lifecycle is honest.
    cancelled = client.post(f"/projects/{project_id}/research/{run_id}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert client.post(f"/projects/{project_id}/research/{run_id}/confirm", headers=headers).status_code == 409

    draft2 = client.post(f"/projects/{project_id}/research", json={}, headers=headers).json()
    run2 = draft2["id"]
    confirmed = client.post(f"/projects/{project_id}/research/{run2}/confirm", headers=headers)
    assert confirmed.status_code == 202, confirmed.text
    assert confirmed.json()["status"] == "queued"
    final = client.get(f"/projects/{project_id}/research/{run2}", headers=headers).json()
    assert final["status"] in {"completed", "partial", "failed"}
    assert final["reportAvailable"] is True
    assert final["researchTasks"] and all(task["status"] != "pending" for task in final["researchTasks"])
    report = client.get(f"/projects/{project_id}/research/{run2}/report", headers=headers)
    assert report.status_code == 200
    assert report.json()["title"]

    events = client.get(f"/projects/{project_id}/research/{run2}/events", headers=headers).json()["events"]
    assert events and any(event["type"] == "task.running" for event in events)
    tail = client.get(
        f"/projects/{project_id}/research/{run2}/events",
        params={"after": events[0]["id"]},
        headers=headers,
    ).json()["events"]
    assert [event["id"] for event in tail] == [event["id"] for event in events[1:]]

    with client.stream(
        "GET", f"/projects/{project_id}/research/{run2}/events/stream", headers=headers
    ) as stream:
        assert stream.status_code == 200
        assert stream.headers["content-type"].startswith("text/event-stream")
        frames = "".join(stream.iter_text())
    assert "event: done" in frames
    assert "task.running" in frames
    assert '"status": "' in frames

    # Retry is allowed for partial/failed runs, not terminal completed/cancelled ones.
    if final["status"] == "partial":
        assert client.post(f"/projects/{project_id}/research/{run2}/retry", headers=headers).status_code == 202
    else:
        assert client.post(f"/projects/{project_id}/research/{run2}/retry", headers=headers).status_code == 409
    client.close()

    # SQLite restart persistence of project-linked research runs.
    restarted = make_client(database_url)
    login = restarted.post(
        "/auth/login", json={"email": "founder@example.com", "password": "password123"}
    )
    headers_again = {"Authorization": f"Bearer {login.json()['token']}"}
    reloaded = restarted.get(f"/projects/{project_id}/research/{run2}", headers=headers_again)
    assert reloaded.status_code == 200
    assert reloaded.json()["researchPlan"] is not None
    assert reloaded.json()["reportAvailable"] is True
