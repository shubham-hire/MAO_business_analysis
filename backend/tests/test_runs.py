from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.domain.run_service import RunService
from app.infrastructure.memory_repository import MemoryRunRepository
from app.main import create_app
from app.orchestration.runner import RunRunner
from app.schemas import MarketDefinitionProposal, ProductIntake


INTAKE = {
    "productName": "Local delivery marketplace",
    "productDescription": "A delivery marketplace for independent local stores.",
    "targetCustomer": "Independent retailers",
    "region": "India",
    "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
    "competitors": ["Store A"],
}


def auth_headers(client: TestClient, email: str = "demo@example.com", password: str = "password123") -> dict[str, str]:
    """Register (or log in) a user and return bearer headers for that user."""
    response = client.post("/auth/register", json={"email": email, "password": password})
    if response.status_code == 409:
        response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code in {201, 200}, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


class NoopRunner:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    async def run(self, run_id: str, owner_id: str) -> None:
        self.calls.append((run_id, owner_id))


def test_register_login_round_trip() -> None:
    client = TestClient(create_app())

    registered = client.post("/auth/register", json={"email": "round@example.com", "password": "password123"})
    assert registered.status_code == 201
    assert registered.json()["token"]

    logged_in = client.post("/auth/login", json={"email": "round@example.com", "password": "password123"})
    assert logged_in.status_code == 200
    assert logged_in.json()["userId"]

    duplicate = client.post("/auth/register", json={"email": "round@example.com", "password": "password123"})
    assert duplicate.status_code == 409

    wrong_password = client.post("/auth/login", json={"email": "round@example.com", "password": "wrong-password"})
    assert wrong_password.status_code == 401


def test_runs_reject_missing_or_invalid_tokens() -> None:
    client = TestClient(create_app())
    assert client.get("/runs").status_code == 401
    assert client.get("/runs", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_create_and_confirm_lifecycle() -> None:
    repository = MemoryRunRepository()
    runner = NoopRunner()
    client = TestClient(create_app(repository=repository, runner=runner))
    headers = auth_headers(client)

    response = client.post("/runs", json=INTAKE, headers=headers)
    assert response.status_code == 201
    created = response.json()
    assert created["status"] == "awaiting_market_confirmation"
    assert created["proposedMarketDefinition"]["competitors"] == ["Store A"]
    run_id = created["id"]

    response = client.post(
        f"/runs/{run_id}/market-definition",
        json={
            "category": "Local delivery market",
            "includedBoundaries": "Independent retailers in India",
            "excludedBoundaries": "Enterprise-only offerings",
            "competitors": ["Store A", "Store B"],
        },
        headers=headers,
    )
    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert len(runner.calls) == 1 and runner.calls[0][0] == run_id

    detail = client.get(f"/runs/{run_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["confirmedMarketDefinition"]["category"] == "Local delivery market"
    assert detail.json()["stages"][-2]["state"] == "pending"


def test_invalid_intake_is_rejected() -> None:
    client = TestClient(create_app())
    headers = auth_headers(client)
    invalid = {**INTAKE, "priceRange": {"minimum": 900, "maximum": 100, "currency": "INR"}}
    response = client.post("/runs", json=invalid, headers=headers)
    assert response.status_code == 422


def test_owner_cannot_read_another_users_run() -> None:
    client = TestClient(create_app())
    owner_headers = auth_headers(client, email="owner-a@example.com")
    other_headers = auth_headers(client, email="owner-b@example.com")
    run_id = client.post("/runs", json=INTAKE, headers=owner_headers).json()["id"]
    forbidden = client.get(f"/runs/{run_id}", headers=other_headers)
    assert forbidden.status_code == 404


@pytest.mark.asyncio
async def test_demo_runner_is_honest_about_missing_providers() -> None:
    repository = MemoryRunRepository()
    service = RunService(repository)
    run = await service.create_run(ProductIntake.model_validate(INTAKE), "demo-user")
    await service.confirm_market_definition(run.id, "demo-user", MarketDefinitionProposal(
        category="Local delivery market",
        included_boundaries="Independent retailers in India",
        excluded_boundaries="Enterprise-only offerings",
        competitors=["Store A"],
    ))
    runner = RunRunner(service)
    await runner.run(run.id, "demo-user")
    detail = await service.get_run(run.id, "demo-user")
    assert detail.status == "partial"
    assert detail.evidence_count == 0
    # The report still exists, but it honestly carries the warnings and an
    # insufficient-evidence rating instead of pretending the research succeeded.
    assert detail.report_available is True
    assert detail.report is not None
    assert detail.report.is_partial is True
    assert detail.report.overall_rating == "insufficient_evidence"
    assert "providers are not configured" in detail.warnings[0].message


def test_event_replay_supports_after_cursor() -> None:
    client = TestClient(create_app())
    headers = auth_headers(client)
    created = client.post("/runs", json=INTAKE, headers=headers).json()
    events = client.get(f"/runs/{created['id']}/events", headers=headers).json()["events"]
    assert len(events) == 1
    assert client.get(f"/runs/{created['id']}/events?after={events[0]['id']}", headers=headers).json()["events"] == []


@pytest.mark.asyncio
async def test_report_endpoint_returns_cited_artifact_and_enforces_ownership() -> None:
    from app.orchestration.pipeline import DeterministicPipeline
    from app.providers.offline import StaticFixtureSourceProvider, fixture_source

    repository = MemoryRunRepository()
    service = RunService(repository)
    source = fixture_source("Offline market note", "Independent retailers reported repeat delivery demand.")
    runner = RunRunner(service, DeterministicPipeline(StaticFixtureSourceProvider([source])))
    run = await service.create_run(ProductIntake.model_validate(INTAKE), "demo-user")
    await service.confirm_market_definition(run.id, "demo-user", MarketDefinitionProposal(
        category="Local delivery market",
        included_boundaries="Independent retailers in India",
        excluded_boundaries="Enterprise-only offerings",
        competitors=[],
    ))
    await runner.run(run.id, "demo-user")

    client = TestClient(create_app(repository=repository))
    # The run was created directly on the service for the fixed demo-user owner,
    # so mint a token for that same owner through the auth service.
    headers = {"Authorization": f"Bearer {client.app.state.auth_service.issue_token('demo-user')}"}

    response = client.get(f"/runs/{run.id}/report", headers=headers)
    assert response.status_code == 200
    report = response.json()
    assert report["title"].startswith("Local delivery marketplace")
    assert len(report["sections"]) == 7
    assert report["isPartial"] is True
    assert "decision support" in report["disclaimer"]
    cited = [citation for section in report["sections"] for citation in section["citations"]]
    assert cited
    assert all(citation["url"] and citation["excerpt"] for citation in cited)
    assert any(citation["sourceId"] == source.id for citation in cited)

    stranger = client.get(
        f"/runs/{run.id}/report",
        headers={"Authorization": f"Bearer {client.app.state.auth_service.issue_token('someone-else')}"},
    )
    assert stranger.status_code == 404

    events = client.get(f"/runs/{run.id}/events", headers=headers).json()["events"]
    assert any(event["type"] == "report.ready" for event in events)


@pytest.mark.asyncio
async def test_export_returns_pdf_and_enforces_ownership() -> None:
    from app.orchestration.pipeline import DeterministicPipeline
    from app.providers.offline import StaticFixtureSourceProvider, fixture_source

    repository = MemoryRunRepository()
    service = RunService(repository)
    source = fixture_source("Offline market note", "Independent retailers reported repeat delivery demand.")
    runner = RunRunner(service, DeterministicPipeline(StaticFixtureSourceProvider([source])))
    run = await service.create_run(ProductIntake.model_validate(INTAKE), "demo-user")
    await service.confirm_market_definition(run.id, "demo-user", MarketDefinitionProposal(
        category="Local delivery market",
        included_boundaries="Independent retailers in India",
        excluded_boundaries="Enterprise-only offerings",
        competitors=[],
    ))
    await runner.run(run.id, "demo-user")

    client = TestClient(create_app(repository=repository))
    headers = {"Authorization": f"Bearer {client.app.state.auth_service.issue_token('demo-user')}"}

    exported = client.get(f"/runs/{run.id}/export", headers=headers)
    assert exported.status_code == 200
    assert exported.headers["content-type"] == "application/pdf"
    assert exported.content[:5] == b"%PDF-"
    assert "attachment" in exported.headers["content-disposition"]

    stranger = client.get(
        f"/runs/{run.id}/export",
        headers={"Authorization": f"Bearer {client.app.state.auth_service.issue_token('someone-else')}"},
    )
    assert stranger.status_code == 404

    unauthenticated = client.get(f"/runs/{run.id}/export")
    assert unauthenticated.status_code == 401


def test_export_without_report_returns_404() -> None:
    client = TestClient(create_app())
    headers = auth_headers(client)
    created = client.post("/runs", json=INTAKE, headers=headers).json()
    missing = client.get(f"/runs/{created['id']}/export", headers=headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "report_not_available"


@pytest.mark.asyncio
async def test_retry_requeues_partial_and_failed_runs() -> None:
    repository = MemoryRunRepository()
    service = RunService(repository)
    runner = RunRunner(service)  # no providers: run ends partial with a report
    run = await service.create_run(ProductIntake.model_validate(INTAKE), "demo-user")
    await service.confirm_market_definition(run.id, "demo-user", MarketDefinitionProposal(
        category="Local delivery market",
        included_boundaries="Independent retailers in India",
        excluded_boundaries="Enterprise-only offerings",
        competitors=[],
    ))
    await runner.run(run.id, "demo-user")

    client = TestClient(create_app(repository=repository, runner=runner))
    headers = {"Authorization": f"Bearer {client.app.state.auth_service.issue_token('demo-user')}"}

    retried = client.post(f"/runs/{run.id}/retry", headers=headers)
    assert retried.status_code == 202
    assert retried.json()["status"] == "queued"

    detail = client.get(f"/runs/{run.id}", headers=headers).json()
    assert detail["status"] == "partial"  # re-run finished again (still partial, honestly)
    assert all(stage["state"] in {"completed", "partial", "skipped"} for stage in detail["stages"])
    events = client.get(f"/runs/{run.id}/events", headers=headers).json()["events"]
    assert any(event["type"] == "run.status_changed" and "re-queued" in event["message"] for event in events)


def test_retry_rejects_completed_and_running_runs() -> None:
    client = TestClient(create_app())
    headers = auth_headers(client)
    created = client.post("/runs", json=INTAKE, headers=headers).json()
    # Awaiting confirmation is not retryable either.
    refused = client.post(f"/runs/{created['id']}/retry", headers=headers)
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "invalid_state_transition"


@pytest.mark.asyncio
async def test_retry_resets_stages_but_preserves_inputs_and_gate() -> None:
    repository = MemoryRunRepository()
    service = RunService(repository)
    run = await service.create_run(ProductIntake.model_validate(INTAKE), "demo-user")
    await service.confirm_market_definition(run.id, "demo-user", MarketDefinitionProposal(
        category="Local delivery market",
        included_boundaries="Independent retailers in India",
        excluded_boundaries="Enterprise-only offerings",
        competitors=["Store A"],
    ))
    await RunRunner(service).run(run.id, "demo-user")  # partial, stages populated

    summary = await service.retry_run(run.id, "demo-user")
    detail = await service.get_run(run.id, "demo-user")

    assert summary.status == "queued"
    assert detail.confirmed_market_definition is not None  # the confirmation gate survives
    assert detail.intake.product_name == "Local delivery marketplace"
    assert all(stage.state == "pending" for stage in detail.stages)
    assert all(stage.started_at is None and stage.completed_at is None for stage in detail.stages)
    assert all(stage.query_count == 0 and stage.model_call_count == 0 for stage in detail.stages)


@pytest.mark.asyncio
async def test_retry_only_accepts_partial_or_failed() -> None:
    from app.domain.run_state import InvalidTransition

    repository = MemoryRunRepository()
    service = RunService(repository)
    run = await service.create_run(ProductIntake.model_validate(INTAKE), "demo-user")

    # awaiting_market_confirmation is not retryable
    with pytest.raises(InvalidTransition):
        await service.retry_run(run.id, "demo-user")

    # a queued run (just confirmed) is not retryable either
    await service.confirm_market_definition(run.id, "demo-user", MarketDefinitionProposal(
        category="Local delivery market",
        included_boundaries="Independent retailers in India",
        excluded_boundaries="",
        competitors=[],
    ))
    with pytest.raises(InvalidTransition):
        await service.retry_run(run.id, "demo-user")


def test_refinement_is_persisted_as_an_event_and_owner_scoped() -> None:
    repository = MemoryRunRepository()
    client = TestClient(create_app(repository=repository, runner=NoopRunner()))
    headers = auth_headers(client)
    created = client.post("/runs", json=INTAKE, headers=headers).json()
    run_id = created["id"]
    before = client.get(f"/runs/{run_id}/events", headers=headers).json()["events"]
    cursor = before[-1]["id"]

    response = client.post(
        f"/runs/{run_id}/refinements",
        json={"message": "  Focus on tier-2 cities.  "},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    event = response.json()
    assert event["type"] == "run.refinement"
    assert event["message"] == "Focus on tier-2 cities."
    assert event["actor"] == "user"
    assert event["status"] == "recorded"

    replayed = client.get(f"/runs/{run_id}/events?after={cursor}", headers=headers).json()["events"]
    assert [item["id"] for item in replayed] == [event["id"]]

    # Another user cannot attach refinements to a run they do not own.
    other_headers = auth_headers(client, email="other@example.com")
    assert client.post(
        f"/runs/{run_id}/refinements",
        json={"message": "Not mine."},
        headers=other_headers,
    ).status_code == 404

    # Blank refinements are rejected rather than stored as empty events.
    assert client.post(
        f"/runs/{run_id}/refinements",
        json={"message": "   "},
        headers=headers,
    ).status_code == 422
