"""End-to-end integration tests: HTTP API + JWT auth + SQLite persistence +
the full deterministic pipeline, through the real FastAPI app."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.run_service import RunService
from app.infrastructure.sqlite_repository import SqliteRunRepository
from app.main import create_app
from app.orchestration.pipeline import DeterministicPipeline
from app.orchestration.runner import RunRunner
from app.providers.offline import StaticFixtureSourceProvider, fixture_source


INTAKE = {
    "productName": "Local delivery marketplace",
    "productDescription": "A delivery marketplace for independent local stores.",
    "targetCustomer": "Independent retailers",
    "region": "India",
    "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
    "competitors": ["Store A"],
}

VOICES = [
    "Customers say the price is too expensive for small shops.",
    "Pricing and fees keep going up every quarter.",
    "The delivery was late and support never replied.",
    "Late delivery again this week.",
]


def voice_sources():
    return [fixture_source(f"Voice review {index}", text) for index, text in enumerate(VOICES)]


def register(client: TestClient, email: str, password: str = "password123") -> dict[str, str]:
    """Register, falling back to login when the email already exists."""
    response = client.post("/auth/register", json={"email": email, "password": password})
    if response.status_code == 409:
        response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code in {201, 200}, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def make_client(database_url: str = "sqlite:///:memory:") -> TestClient:
    settings = Settings.from_env({"DATABASE_URL": database_url})
    repository = SqliteRunRepository(database_url)
    service = RunService(repository)
    runner = RunRunner(service, DeterministicPipeline(StaticFixtureSourceProvider(voice_sources())))
    return TestClient(create_app(repository=repository, runner=runner, settings=settings))


@pytest.mark.asyncio
async def test_full_research_lifecycle_through_http_and_sqlite(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path}/runs.db"

    # --- Session 1: register, create, confirm, and let the pipeline finish ---
    client = make_client(database_url)
    headers = register(client, "founder@example.com")

    health = client.get("/healthz")
    assert health.status_code == 200

    created = client.post("/runs", json=INTAKE, headers=headers)
    assert created.status_code == 201
    run_id = created.json()["id"]
    assert created.json()["status"] == "awaiting_market_confirmation"

    # An unauthenticated request must not see anything.
    assert client.get("/runs").status_code == 401
    assert client.get(f"/runs/{run_id}").status_code == 401

    confirmed = client.post(
        f"/runs/{run_id}/market-definition",
        json={
            "category": "Local delivery market",
            "includedBoundaries": "Independent retailers in India",
            "excludedBoundaries": "Enterprise-only offerings",
            "competitors": ["Store A", "Store B"],
        },
        headers=headers,
    )
    assert confirmed.status_code == 202
    assert confirmed.json()["status"] == "queued"
    # TestClient runs the background pipeline before returning the response.

    detail = client.get(f"/runs/{run_id}", headers=headers).json()
    assert detail["status"] in {"partial", "completed"}
    assert detail["reportAvailable"] is True
    assert detail["sourceCount"] >= 4
    assert detail["claimCount"] >= 1
    assert detail["verifiedClaimCount"] >= 1
    assert detail["confirmedMarketDefinition"]["category"] == "Local delivery market"

    stage_names = [stage["name"] for stage in detail["stages"]]
    assert stage_names == [
        "market_statistics",
        "competitor_research",
        "customer_voice",
        "claim_extraction",
        "evidence_verification",
        "assessment",
        "report_generation",
    ]
    assessment = detail["assessment"]
    assert assessment is not None
    assert assessment["overallRating"] in {"favourable", "mixed", "unfavourable", "insufficient_evidence"}
    assert len(assessment["items"]) == 7
    # Four voice sources clear the minimum sample, so themes must be present.
    assert detail["voiceThemes"]
    assert all(theme["mentionCount"] >= 2 for theme in detail["voiceThemes"])

    report = client.get(f"/runs/{run_id}/report", headers=headers)
    assert report.status_code == 200
    assert report.json()["title"].startswith("Local delivery marketplace")
    assert report.json()["voiceThemes"]

    events = client.get(f"/runs/{run_id}/events", headers=headers).json()["events"]
    event_types = [event["type"] for event in events]
    assert "assessment.ready" in event_types
    assert "report.ready" in event_types
    after = client.get(
        f"/runs/{run_id}/events?after={events[0]['id']}", headers=headers
    ).json()["events"]
    assert len(after) == len(events) - 1

    # --- A second user shares the database but sees none of it ---
    other = register(client, "rival@example.com")
    assert client.get(f"/runs/{run_id}", headers=other).status_code == 404
    assert client.get(f"/runs/{run_id}/report", headers=other).status_code == 404
    assert client.get("/runs", headers=other).json() == []

    client.close()

    # --- Session 2: a fresh app instance on the same database file sees the run ---
    restarted = make_client(database_url)
    headers_again = register(restarted, "founder@example.com")
    # The user store persisted too, so the same credentials log in rather than register.
    assert restarted.post(
        "/auth/register", json={"email": "founder@example.com", "password": "password123"}
    ).status_code == 409

    survived = restarted.get(f"/runs/{run_id}", headers=headers_again)
    assert survived.status_code == 200
    assert survived.json()["reportAvailable"] is True
    assert survived.json()["assessment"] is not None
    restarted.close()


def test_invalid_token_is_rejected_and_validation_errors_are_422() -> None:
    client = make_client()
    assert client.get("/runs", headers={"Authorization": "Bearer garbage"}).status_code == 401

    headers = register(client, "validator@example.com")
    bad = {**INTAKE, "priceRange": {"minimum": 900, "maximum": 100, "currency": "INR"}}
    assert client.post("/runs", json=bad, headers=headers).status_code == 422
    client.close()


@pytest.mark.asyncio
async def test_export_pdf_and_retry_over_http(tmp_path) -> None:
    """Export and retry end to end: HTTP + auth + SQLite + the real pipeline."""
    database_url = f"sqlite:///{tmp_path}/runs.db"
    client = make_client(database_url)
    headers = register(client, "exporter@example.com")

    created = client.post("/runs", json=INTAKE, headers=headers).json()
    run_id = created["id"]
    client.post(
        f"/runs/{run_id}/market-definition",
        json={
            "category": "Local delivery market",
            "includedBoundaries": "Independent retailers in India",
            "excludedBoundaries": "Enterprise-only offerings",
            "competitors": ["Store A"],
        },
        headers=headers,
    )

    # Export the PDF for the finished run.
    exported = client.get(f"/runs/{run_id}/export", headers=headers)
    assert exported.status_code == 200
    assert exported.headers["content-type"] == "application/pdf"
    assert exported.content[:5] == b"%PDF-"
    assert ".pdf" in exported.headers["content-disposition"]

    # Retry the (partial) run and let the background pipeline finish again.
    first_detail = client.get(f"/runs/{run_id}", headers=headers).json()
    assert first_detail["status"] == "partial"
    retried = client.post(f"/runs/{run_id}/retry", headers=headers)
    assert retried.status_code == 202
    assert retried.json()["status"] == "queued"

    after = client.get(f"/runs/{run_id}", headers=headers).json()
    assert after["status"] in {"partial", "completed"}
    assert after["reportAvailable"] is True  # fresh artifacts overwrote the old ones
    assert [stage["state"] for stage in after["stages"]].count("pending") == 0

    events = client.get(f"/runs/{run_id}/events", headers=headers).json()["events"]
    assert sum(1 for event in events if "re-queued" in event["message"]) == 1

    # Export and retry stay owner-scoped.
    stranger = register(client, "stranger@example.com")
    assert client.get(f"/runs/{run_id}/export", headers=stranger).status_code == 404
    assert client.post(f"/runs/{run_id}/retry", headers=stranger).status_code == 404

    # A completed-or-partial re-run cannot be retried past the gate:
    # awaiting-confirmation runs are rejected outright.
    fresh = client.post("/runs", json=INTAKE, headers=headers).json()
    refused = client.post(f"/runs/{fresh['id']}/retry", headers=headers)
    assert refused.status_code == 409
    client.close()
