"""Integration and unit tests for conversational M3 dashboard and agent intents."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.agent_builder.execution_repository import MemoryAgentExecutionRepository
from app.agent_builder.repository import MemoryAgentRepository
from app.agent_builder.runtime import AgentExecutionManager
from app.agent_builder.service import AgentService
from app.config import Settings
from app.dashboards.repository import MemoryDashboardRepository
from app.dashboards.service import DashboardService
from app.domain.run_service import RunService
from app.infrastructure.memory_repository import MemoryRunRepository
from app.main import create_app
from app.providers.offline import StaticFixtureSourceProvider, fixture_source
from app.providers.protocols import ProviderResponse
from app.research.registry import AgentRegistry
from app.workspace.action_schemas import AgentDraftProposal
from app.workspace.repository import MemoryWorkspaceRepository
from app.workspace.schemas import ProjectCreate
from app.workspace.service import WorkspaceService


def _sources() -> list:
    return [
        fixture_source(
            "India commerce review",
            "The local delivery market in India grew 18% in 2025. Independent retailers reported repeat delivery demand.",
            "Commerce Institute",
        )
    ]


def make_client(database_url: str) -> TestClient:
    settings = Settings.from_env({
        "DATABASE_URL": database_url,
        "AUTH_SECRET": "integration-test-secret-integration-test-secret",
        "AUTH_TOKEN_HOURS": "24",
    })
    return TestClient(
        create_app(settings=settings, source_provider=StaticFixtureSourceProvider(_sources()))
    )


def register(client: TestClient, email: str = "founder@example.com") -> dict[str, str]:
    response = client.post("/auth/register", json={"email": email, "password": "password123"})
    if response.status_code == 409:
        response = client.post("/auth/login", json={"email": email, "password": "password123"})
    assert response.status_code in {201, 200}, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def project_payload() -> dict:
    return {
        "name": "Local delivery marketplace",
        "productProfile": {
            "productName": "Local delivery marketplace",
            "productDescription": "A delivery marketplace for independent local stores.",
            "targetCustomer": "Independent retailers",
            "region": "India",
            "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
        },
    }


def complete_research(client: TestClient, project_id: str, headers: dict[str, str]) -> None:
    draft = client.post(f"/projects/{project_id}/research", json={}, headers=headers).json()
    client.post(f"/projects/{project_id}/research/{draft['id']}/confirm", headers=headers)


def test_chat_dashboard_modification_create_edit_and_rollback(tmp_path) -> None:
    client = make_client(f"sqlite:///{tmp_path}/chat_dashboard.db")
    headers = register(client)
    project_id = client.post("/projects", json=project_payload(), headers=headers).json()["id"]
    conversation_id = client.post(
        f"/projects/{project_id}/conversations", json={}, headers=headers
    ).json()["id"]
    path = f"/projects/{project_id}/conversations/{conversation_id}/messages"

    no_dashboard = client.post(
        path, json={"message": "Add a dashboard note saying Too early"}, headers=headers
    )
    assert no_dashboard.status_code == 201
    assert no_dashboard.json()["intent"] == "dashboard_modification"
    assert no_dashboard.json()["dashboard"] is None
    assert "No dashboard is linked" in no_dashboard.json()["assistantMessage"]["content"]

    complete_research(client, project_id, headers)
    created = client.post(path, json={"message": "Create a dashboard"}, headers=headers).json()
    assert created["intent"] == "dashboard_modification"
    assert created["dashboard"]["action"] == "created"
    assert created["dashboard"]["versionNumber"] == 1

    noted = client.post(
        path, json={"message": "Add a dashboard note saying Focus on pricing"}, headers=headers
    ).json()
    assert noted["dashboard"]["action"] == "edited"
    assert noted["dashboard"]["versionNumber"] == 2
    dashboard = client.get(f"/projects/{project_id}/dashboard", headers=headers).json()
    assert any(
        widget.get("noteText") == "Focus on pricing"
        for section in dashboard["currentVersion"]["view"]["sections"]
        for widget in section["widgets"]
    )

    renamed = client.post(
        path, json={"message": "Rename the dashboard to Founder view"}, headers=headers
    ).json()
    assert renamed["dashboard"]["versionNumber"] == 3
    assert client.get(f"/projects/{project_id}/dashboard", headers=headers).json()["currentVersion"]["document"]["title"] == "Founder view"

    restored = client.post(
        path, json={"message": "Restore dashboard to version 1"}, headers=headers
    ).json()
    assert restored["dashboard"]["action"] == "restored"
    assert restored["dashboard"]["versionNumber"] == 4
    assert client.get(f"/projects/{project_id}/dashboard", headers=headers).json()["currentVersion"]["document"]["title"] != "Founder view"

    unsupported = client.post(
        path, json={"message": "Add something strange to the dashboard"}, headers=headers
    ).json()
    assert unsupported["dashboard"] is None
    assert "didn't make a dashboard change" in unsupported["assistantMessage"]["content"]
    assert client.get(f"/projects/{project_id}/dashboard", headers=headers).json()["currentVersionNumber"] == 4
    client.close()


def test_chat_agent_creation_modification_execution_and_registry(tmp_path) -> None:
    client = make_client(f"sqlite:///{tmp_path}/chat_agents.db")
    headers = register(client)
    project_id = client.post("/projects", json=project_payload(), headers=headers).json()["id"]
    conversation_id = client.post(
        f"/projects/{project_id}/conversations", json={}, headers=headers
    ).json()["id"]
    path = f"/projects/{project_id}/conversations/{conversation_id}/messages"

    registry = client.post(path, json={"message": "Show available agents"}, headers=headers).json()
    assert registry["intent"] == "agent_registry_query"
    assert "market_specialist" in registry["assistantMessage"]["content"]
    assert "Your agents: none created yet." in registry["assistantMessage"]["content"]

    vague = client.post(path, json={"message": "Create a pricing research agent"}, headers=headers).json()
    assert vague["intent"] == "agent_creation"
    assert vague["agent"] is None
    assert "No agent was created" in vague["assistantMessage"]["content"]

    created = client.post(
        path,
        json={"message": "Create a market research agent called Pricing Scout"},
        headers=headers,
    ).json()
    assert created["intent"] == "agent_creation"
    assert created["agent"] is not None
    assert created["agent"]["template"] == "market_research"
    key = created["agent"]["key"]
    assert client.get(f"/projects/{project_id}/agents/{key}", headers=headers).status_code == 200

    disabled = client.post(path, json={"message": f"Disable agent {key}"}, headers=headers).json()
    assert disabled["intent"] == "agent_modification"
    assert disabled["agent"]["currentVersionNumber"] == 2
    assert disabled["agent"]["enabled"] is False

    enabled = client.post(path, json={"message": f"Enable agent {key}"}, headers=headers).json()
    assert enabled["agent"]["currentVersionNumber"] == 3
    assert enabled["agent"]["enabled"] is True

    focused = client.post(
        path,
        json={"message": f"Add focus subscription pricing to agent {key}"},
        headers=headers,
    ).json()
    assert focused["intent"] == "agent_modification"
    assert focused["agent"]["currentVersionNumber"] == 4
    assert "subscription pricing" in focused["agent"]["focusTerms"]

    queued = client.post(path, json={"message": f"Run agent {key}"}, headers=headers).json()
    assert queued["intent"] == "agent_execution"
    assert queued["agentExecution"] is not None
    execution_id = queued["agentExecution"]["id"]
    final = client.get(
        f"/projects/{project_id}/agent-executions/{execution_id}", headers=headers
    ).json()
    assert final["status"] in {"queued", "running", "completed", "partial"}
    import time

    for _ in range(50):
        if final["status"] in {"completed", "partial", "failed"}:
            break
        time.sleep(0.05)
        final = client.get(
            f"/projects/{project_id}/agent-executions/{execution_id}", headers=headers
        ).json()
    assert final["status"] in {"completed", "partial"}
    assert final["result"]["sources"]

    missing = client.post(path, json={"message": "Run agent does_not_exist"}, headers=headers).json()
    assert missing["agentExecution"] is None
    assert "could not find a unique persistent agent" in missing["assistantMessage"]["content"]
    client.close()


@pytest.mark.asyncio
async def test_invalid_llm_agent_proposal_is_rejected_without_mutation() -> None:
    from app.workspace.action_schemas import AgentDraftProposal

    class InvalidProposalProvider:
        def __init__(self, value: object) -> None:
            self.value = value

        async def generate_structured(self, *_args, **_kwargs):
            return ProviderResponse(status="available", provider="scripted", value=self.value)

    # Missing required template permissions: schema-valid but rejected by registry policy.
    bad_config = AgentDraftProposal.model_validate({
        "config": {
            "key": "unsafe_agent",
            "name": "Unsafe Agent",
            "description": "Should be rejected by policy.",
            "template": "market_research",
            "capabilities": ["source_collection"],
            "permissions": ["call_llm"],
            "defaultBudget": {"maxIterations": 1, "maxQueries": 2, "maxModelCalls": 2, "maxSources": 5, "timeoutSeconds": 30},
            "maxBudget": {"maxIterations": 2, "maxQueries": 4, "maxModelCalls": 4, "maxSources": 10, "timeoutSeconds": 60},
        }
    })

    workspace = WorkspaceService(
        MemoryWorkspaceRepository(), llm_provider=InvalidProposalProvider(bad_config)
    )
    agent_service = AgentService(workspace, MemoryAgentRepository(), AgentRegistry())
    workspace.agent_service = agent_service
    project = await workspace.create_project(
        "user-1",
        ProjectCreate(name="Safety", product_profile={
            "productName": "Safety product",
            "productDescription": "A product used to test policy validation.",
            "targetCustomer": "Testers",
            "region": "India",
            "priceRange": {"minimum": 10, "maximum": 20, "currency": "INR"},
        }),
    )
    conversation = await workspace.create_conversation(project.id, "user-1")
    from app.workspace.schemas import ChatRequest

    response = await workspace.send_message(
        project.id, conversation.id, "user-1", ChatRequest(message="Create a market research agent called Unsafe")
    )
    assert response.intent.value == "agent_creation"
    assert "No agent was created" in response.assistant_message.content
    assert await agent_service.list_agents(project.id, "user-1") == []


def test_chat_pin_comparison_to_dashboard(tmp_path) -> None:
    client = make_client(f"sqlite:///{tmp_path}/chat_pin_cmp.db")
    headers = register(client)
    project_id = client.post("/projects", json=project_payload(), headers=headers).json()["id"]
    conversation_id = client.post(
        f"/projects/{project_id}/conversations", json={}, headers=headers
    ).json()["id"]
    path = f"/projects/{project_id}/conversations/{conversation_id}/messages"

    complete_research(client, project_id, headers)
    client.post(path, json={"message": "Create a dashboard"}, headers=headers)

    only_one = client.post(
        path,
        json={"message": "Pin a comparison of the last two runs to the dashboard"},
        headers=headers,
    ).json()
    assert only_one["intent"] == "dashboard_modification"
    assert only_one["dashboard"] is None
    assert "At least two completed or partial research runs" in only_one["assistantMessage"]["content"]

    complete_research(client, project_id, headers)
    pinned = client.post(
        path,
        json={"message": "Pin a comparison of the last two runs to the dashboard"},
        headers=headers,
    ).json()
    assert pinned["intent"] == "dashboard_modification"
    assert pinned["dashboard"]["action"] == "edited"
    assert pinned["dashboard"]["versionNumber"] == 2
    dashboard = client.get(f"/projects/{project_id}/dashboard", headers=headers).json()
    assert any(
        widget["kind"] == "run_comparison" and widget.get("comparison") is not None
        for section in dashboard["currentVersion"]["view"]["sections"]
        for widget in section["widgets"]
    )
    client.close()
