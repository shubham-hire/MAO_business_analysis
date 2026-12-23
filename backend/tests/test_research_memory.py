"""Unit and integration tests for bounded research memory and chat integration."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.run_service import RunService
from app.infrastructure.sqlite_repository import SqliteRunRepository
from app.main import create_app
from app.providers.offline import StaticFixtureSourceProvider, fixture_source
from app.providers.protocols import ProviderResponse
from app.research.memory import (
    ResearchMemory,
    build_research_memory,
    format_research_memory,
    research_citation_footer,
)
from app.research.orchestrator import ResearchOrchestrator
from app.research.service import ResearchService
from app.workspace.repository import MemoryWorkspaceRepository
from app.workspace.schemas import ChatRequest, ProductProfile, ProjectCreate
from app.workspace.service import WorkspaceService


def profile_payload() -> dict:
    return {
        "productName": "Local delivery marketplace",
        "productDescription": "A delivery marketplace for independent local stores.",
        "targetCustomer": "Independent retailers",
        "region": "India",
        "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
        "competitors": ["Store A"],
    }


def register(client: TestClient, email: str = "founder@example.com") -> dict[str, str]:
    response = client.post("/auth/register", json={"email": email, "password": "password123"})
    if response.status_code == 409:
        response = client.post("/auth/login", json={"email": email, "password": "password123"})
    assert response.status_code in {201, 200}, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_empty_research_memory_is_honest() -> None:
    memory = ResearchMemory(project_id="proj-1")
    assert memory.empty
    assert format_research_memory(memory) == "Research memory: No research runs are linked to this project yet."
    assert research_citation_footer(memory) == ""


@pytest.mark.asyncio
async def test_research_memory_prefers_verified_claims_and_bounds_output() -> None:
    workspace = WorkspaceService(MemoryWorkspaceRepository())
    run_service = RunService(SqliteRunRepository("sqlite:///:memory:"))
    research = ResearchService(workspace, run_service)
    user = "user-1"
    project = await workspace.create_project(user, ProjectCreate.model_validate({
        "name": "Delivery marketplace", "productProfile": profile_payload(),
    }))
    source = fixture_source(
        "Market report",
        "Independent retailers reported repeat delivery demand in tier-2 cities.",
        publisher="oecd.org",
    )

    class SingleSourceProvider:
        async def collect(self, _run, _stage):
            return ProviderResponse(status="available", provider="offline_fixture", value=[source])

    created = await research.create_draft(project.id, user)
    await research.confirm_run(project.id, created.id, user)
    await ResearchOrchestrator(
        run_service, source_provider=SingleSourceProvider(), registry=research.registry
    ).run(created.id, user, project_id=project.id)

    memory = await build_research_memory(project.id, user, run_service)
    rendered = format_research_memory(memory)
    footer = research_citation_footer(memory)
    assert len(rendered) <= 2200
    assert "RESEARCH MEMORY" in rendered
    assert "VERIFIED CLAIMS" in rendered
    assert "UNTRUSTED SOURCE EXCERPT" in rendered
    assert "Independent retailers reported repeat delivery demand" in rendered
    assert "SOURCE CITATIONS (deterministic footer)" in rendered
    assert "Market report" in footer and "oecd.org" in footer and source.url in footer
    assert footer.startswith("Sources:\n")
    # Only verified claims are surfaced as facts.
    detail = await run_service.get_run(created.id, user, project.id)
    assert detail.claims and any(
        claim.verification_status.value == "unsupported" for claim in detail.claims
    ) is False

    bounded = format_research_memory(memory, max_chars=420)
    assert len(bounded) <= 420
    assert "SOURCE CITATIONS" in bounded  # deterministic footer survives truncation


@pytest.mark.asyncio
async def test_chat_creates_research_draft_and_guards_missing_profile() -> None:
    workspace = WorkspaceService(MemoryWorkspaceRepository())
    run_service = RunService(SqliteRunRepository("sqlite:///:memory:"))
    research = ResearchService(workspace, run_service)
    workspace.research_service = research
    user = "user-1"

    minimal = await workspace.create_project(user, ProjectCreate(name="Minimal"))
    conv = await workspace.create_conversation(minimal.id, user)
    blocked = await workspace.send_message(
        minimal.id, conv.id, user, ChatRequest(message="Research competitor pricing in India")
    )
    assert blocked.intent.value == "new_research_request"
    assert blocked.assistant_message.provider == "system"
    assert blocked.research_run is None
    assert "productDescription" in blocked.assistant_message.content
    assert "priceRange" in blocked.assistant_message.content
    assert await research.list_runs(minimal.id, user) == []

    full = await workspace.create_project(user, ProjectCreate.model_validate({
        "name": "Delivery marketplace", "productProfile": profile_payload(),
    }))
    full_conv = await workspace.create_conversation(full.id, user)
    created = await workspace.send_message(
        full.id, full_conv.id, user, ChatRequest(message="Research competitor pricing in India")
    )
    assert created.intent.value == "new_research_request"
    assert created.assistant_message.provider == "system"
    assert created.research_run is not None
    assert created.research_run.status.value == "awaiting_market_confirmation"
    assert created.research_run.project_id == full.id
    assert created.research_run.conversation_id == full_conv.id
    assert created.research_run.research_request is not None
    assert created.research_run.research_request.origin == "chat"
    assert "awaiting" in created.assistant_message.content.lower() or "confirmation" in created.assistant_message.content.lower()


@pytest.mark.asyncio
async def test_chat_uses_bounded_research_memory_for_grounded_replies() -> None:
    workspace = WorkspaceService(MemoryWorkspaceRepository())
    run_service = RunService(SqliteRunRepository("sqlite:///:memory:"))
    research = ResearchService(workspace, run_service)
    workspace.research_service = research
    user = "user-1"

    project = await workspace.create_project(user, ProjectCreate.model_validate({
        "name": "Delivery marketplace", "productProfile": profile_payload(),
    }))
    source = fixture_source(
        "Market report",
        "Independent retailers reported repeat delivery demand in tier-2 cities.",
        publisher="oecd.org",
    )

    class SingleSourceProvider:
        async def collect(self, _run, _stage):
            return ProviderResponse(status="available", provider="offline_fixture", value=[source])

    created = await research.create_draft(project.id, user)
    await research.confirm_run(project.id, created.id, user)
    await ResearchOrchestrator(
        run_service, source_provider=SingleSourceProvider(), registry=research.registry
    ).run(created.id, user, project_id=project.id)

    conv = await workspace.create_conversation(project.id, user)
    answer = await workspace.send_message(
        project.id, conv.id, user, ChatRequest(message="What do you know from the research?")
    )
    assert answer.intent.value == "information_query"
    assert answer.assistant_message.provider == "offline"
    assert "UNTRUSTED SOURCE EXCERPT" in answer.assistant_message.content
    assert "SOURCE CITATIONS" in answer.assistant_message.content
    assert source.url in answer.assistant_message.content
    assert "No research runs are linked" not in answer.assistant_message.content

    class RecordingChatProvider:
        def __init__(self) -> None:
            self.prompts: list[str] = []

        async def generate_text(self, system_prompt, messages, *, max_tokens=None):
            self.prompts.append(system_prompt)
            return ProviderResponse(status="available", provider="fake", value="Grounded answer.")

    chat = RecordingChatProvider()
    workspace.chat_provider = chat
    await workspace.send_message(
        project.id, conv.id, user, ChatRequest(message="Tell me about the saved profile")
    )
    assert "RESEARCH MEMORY" in chat.prompts[-1]
    assert "UNTRUSTED SOURCE EXCERPT" in chat.prompts[-1]
    assert source.url in chat.prompts[-1]


def test_http_chat_research_request_and_grounded_follow_up(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path}/chat_research.db"
    settings = Settings.from_env({
        "DATABASE_URL": database_url,
        "AUTH_SECRET": "integration-test-secret-integration-test-secret",
        "AUTH_TOKEN_HOURS": "24",
    })
    client = TestClient(create_app(settings=settings))
    headers = register(client)

    project = client.post("/projects", json={
        "name": "Delivery marketplace", "productProfile": profile_payload(),
    }, headers=headers).json()
    project_id = project["id"]
    conversation = client.post(f"/projects/{project_id}/conversations", json={}, headers=headers).json()
    conv_id = conversation["id"]
    message_path = f"/projects/{project_id}/conversations/{conv_id}/messages"

    first = client.post(
        message_path, json={"message": "Research competitor pricing in India"}, headers=headers
    )
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["intent"] == "new_research_request"
    assert body["assistantMessage"]["provider"] == "system"
    assert body["researchRun"] is not None
    run_id = body["researchRun"]["id"]
    assert body["researchRun"]["status"] == "awaiting_market_confirmation"
    assert body["researchRun"]["projectId"] == project_id
    assert body["researchRun"]["conversationId"] == conv_id
    assert client.get(f"/projects/{project_id}/research", headers=headers).json()[0]["id"] == run_id

    confirmed = client.post(f"/projects/{project_id}/research/{run_id}/confirm", headers=headers)
    assert confirmed.status_code == 202
    detail = client.get(f"/projects/{project_id}/research/{run_id}", headers=headers).json()
    assert detail["status"] in {"completed", "partial", "failed"}

    follow_up = client.post(
        message_path, json={"message": "What do you know from the research?"}, headers=headers
    )
    assert follow_up.status_code == 201
    assert follow_up.json()["intent"] == "information_query"
    assert follow_up.json()["researchRun"] is None
    assert follow_up.json()["assistantMessage"]["provider"] == "offline"
