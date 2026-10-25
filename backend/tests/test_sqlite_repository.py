from __future__ import annotations

import pytest

from app.domain.run_service import RunService
from app.infrastructure.sqlite_repository import SqliteRunRepository
from app.orchestration.pipeline import DeterministicPipeline
from app.orchestration.runner import RunRunner
from app.providers.offline import StaticFixtureSourceProvider, fixture_source
from app.schemas import MarketDefinitionProposal, ProductIntake


INTAKE = {
    "productName": "Local delivery marketplace",
    "productDescription": "A delivery marketplace for independent local stores.",
    "targetCustomer": "Independent retailers",
    "region": "India",
    "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
    "competitors": ["Store A"],
}


@pytest.mark.asyncio
async def test_sqlite_repository_round_trips_full_run_snapshot() -> None:
    repository = SqliteRunRepository("sqlite:///:memory:")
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

    detail = await service.get_run(run.id, "demo-user")

    assert detail.status == "partial"
    assert detail.report_available is True
    assert detail.report is not None
    assert detail.assessment is not None
    assert detail.sources[0].id == source.id
    assert detail.claims[0].verification_status == "verified"
    assert detail.confirmed_market_definition is not None
    assert detail.stages[-2].name == "assessment"

    listed = await service.list_runs("demo-user")
    assert [item.id for item in listed] == [run.id]

    stranger = await repository.get(run.id, "someone-else")
    assert stranger is None
    assert await repository.list("someone-else") == []


@pytest.mark.asyncio
async def test_sqlite_events_support_after_cursor() -> None:
    repository = SqliteRunRepository("sqlite:///:memory:")
    service = RunService(repository)
    run = await service.create_run(ProductIntake.model_validate(INTAKE), "demo-user")

    all_events = await repository.events(run.id, "demo-user")
    assert all_events is not None and len(all_events) >= 1

    cursor = all_events[0].id
    remaining = await repository.events(run.id, "demo-user", cursor)
    assert remaining is not None
    assert [event.id for event in remaining] == [event.id for event in all_events[1:]]

    assert await repository.events(run.id, "someone-else") is None
    assert await repository.events("missing-run", "demo-user") is None
