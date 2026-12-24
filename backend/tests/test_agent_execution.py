"""Unit and integration tests for vetted tools and sandboxed user-agent executions."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.agent_builder.execution_schemas import AgentExecutionStatus
from app.agent_builder.runtime import AgentExecutionManager
from app.agent_builder.tools import (
    PermittedLLMProvider,
    PermittedSourceProvider,
    TOOL_REGISTRY,
    ToolAudit,
)
from app.config import Settings
from app.domain.run_service import RunService
from app.main import create_app
from app.providers.offline import StaticFixtureSourceProvider, fixture_source
from app.providers.protocols import ProviderResponse
from app.providers.tavily import build_search_queries
from app.research.registry import BUILT_IN_AGENTS, AgentRegistry
from app.research.schemas import AgentPermission, AgentTemplate
from app.schemas import ProductIntake, RunStatus


def _sources() -> list:
    return [
        fixture_source(
            "India commerce review",
            "The local delivery market in India grew 18% in 2025. Independent retailers reported repeat delivery demand.",
            "Commerce Institute",
        ),
        fixture_source(
            "Retail pricing bulletin",
            "Subscription fees for delivery software in India ranged from 100 INR to 500 INR in 2025.",
            "Retail Bulletin",
        ),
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


def project_payload(complete: bool = True) -> dict:
    profile = {
        "productName": "Local delivery marketplace",
        "productDescription": "A delivery marketplace for independent local stores.",
        "targetCustomer": "Independent retailers",
        "region": "India",
        "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
    }
    return {"name": "Local delivery marketplace", "productProfile": profile if complete else {}}


def agent_config(**overrides) -> dict:
    builtin = next(item for item in BUILT_IN_AGENTS if item.template == AgentTemplate.MARKET_RESEARCH)
    payload = {
        "key": "pricing_scout",
        "name": "Pricing Scout",
        "description": "Collect bounded public pricing evidence.",
        "template": "market_research",
        "capabilities": ["source_collection", "pricing_research"],
        "focusTerms": ["subscription pricing"],
        "permissions": [p.value for p in builtin.permissions if p != AgentPermission.CALL_LLM],
        "defaultBudget": builtin.default_budget.model_dump(by_alias=True),
        "maxBudget": builtin.max_budget.model_dump(by_alias=True),
        "memoryScope": "project",
    }
    payload.update(overrides)
    return payload


@pytest.mark.asyncio
async def test_tool_registry_is_vetted_and_fails_closed() -> None:
    assert set(TOOL_REGISTRY) == set(AgentPermission)
    assert all(spec.sandboxed for spec in TOOL_REGISTRY.values())
    assert all("code" not in spec.input_schema for spec in TOOL_REGISTRY.values())

    audit = ToolAudit()

    class ForbiddenProvider:
        called = False

        async def generate_structured(self, *_args, **_kwargs):
            self.called = True
            return ProviderResponse(status="available", provider="forbidden", value=None)

        async def collect(self, *_args, **_kwargs):
            self.called = True
            return ProviderResponse(status="available", provider="forbidden", value=[])

    llm = ForbiddenProvider()
    proxy_llm = PermittedLLMProvider(llm, {AgentPermission.READ_CLAIMS}, audit)
    response = await proxy_llm.generate_structured("system", "user", dict)
    assert response.status == "unavailable"
    assert response.error_code == "permission_denied"
    assert llm.called is False
    assert "call_llm: permission denied" in audit.denied

    source = ForbiddenProvider()
    proxy_source = PermittedSourceProvider(source, {AgentPermission.READ_SOURCES}, audit)
    with pytest.raises(PermissionError, match="search_sources"):
        await proxy_source.collect(None, "market_statistics")
    assert source.called is False
    assert "search_sources: permission denied" in audit.denied


def test_focus_terms_and_memory_scope_change_execution_inputs() -> None:
    intake = ProductIntake.model_validate({
        "productName": "Local delivery marketplace",
        "productDescription": "A delivery marketplace for independent local stores.",
        "targetCustomer": "Independent retailers",
        "region": "India",
        "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
    })
    from datetime import datetime, timezone
    from app.domain.run_snapshot import RunSnapshot

    now = datetime.now(timezone.utc)
    run = RunSnapshot("run-1", "user-1", intake, now, now, RunStatus.DRAFT, "Local delivery market")
    baseline = build_search_queries(run, "market_statistics", limit=2)
    focused = build_search_queries(run, "market_statistics", limit=2, focus_terms=["subscription pricing"])
    assert all("subscription pricing" in query for query in focused)
    assert focused[0] != baseline[0]

    class FakeProject:
        product_profile = intake.__class__.__name__ and type("Profile", (), {
            "product_name": "Local delivery marketplace",
            "target_customer": "Independent retailers",
            "region": "India",
            "additional_context": "Focus on tier-2 cities",
        })()

    task_focus = AgentExecutionManager._focus_terms(FakeProject(), ["pricing"], "Compare fees", "task")
    project_focus = AgentExecutionManager._focus_terms(FakeProject(), ["pricing"], "Compare fees", "project")
    assert len(project_focus) > len(task_focus)
    assert "Focus on tier-2 cities" in project_focus
    assert "Focus on tier-2 cities" not in task_focus


def test_agent_execution_http_lifecycle_permissions_and_isolation(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path}/agent_executions.db"
    client = make_client(database_url)
    headers = register(client)
    other_headers = register(client, "other@example.com")
    project_id = client.post("/projects", json=project_payload(), headers=headers).json()["id"]
    sparse_id = client.post("/projects", json=project_payload(complete=False), headers=headers).json()["id"]

    created = client.post(f"/projects/{project_id}/agents", json=agent_config(), headers=headers)
    assert created.status_code == 201, created.text

    missing_profile = client.post(
        f"/projects/{sparse_id}/agents/pricing_scout/execute", headers=headers
    )
    assert missing_profile.status_code == 422
    assert missing_profile.json()["error"]["code"] == "agent_execution_missing_inputs"
    assert "productDescription" in missing_profile.json()["error"]["details"]["missingFields"]

    claim_builtin = next(item for item in BUILT_IN_AGENTS if item.template == AgentTemplate.CLAIM_EXTRACTION)
    downstream = client.post(
        f"/projects/{project_id}/agents",
        json=agent_config(
            key="claim_runner",
            template="claim_extraction",
            capabilities=["claim_extraction"],
            permissions=[p.value for p in claim_builtin.permissions],
            defaultBudget=claim_builtin.default_budget.model_dump(by_alias=True),
            maxBudget=claim_builtin.max_budget.model_dump(by_alias=True),
        ),
        headers=headers,
    )
    assert downstream.status_code == 201, downstream.text
    no_run = client.post(f"/projects/{project_id}/agents/claim_runner/execute", headers=headers)
    assert no_run.status_code == 422
    assert no_run.json()["error"]["code"] == "agent_execution_missing_inputs"

    over_budget = client.post(
        f"/projects/{project_id}/agents/pricing_scout/execute",
        json={"budget": {"maxIterations": 5, "maxQueries": 20, "maxModelCalls": 10, "maxSources": 50, "timeoutSeconds": 290}},
        headers=headers,
    )
    assert over_budget.status_code == 422
    assert over_budget.json()["error"]["code"] == "agent_policy_violation"

    queued = client.post(
        f"/projects/{project_id}/agents/pricing_scout/execute",
        json={"objective": "Assess subscription pricing in India"},
        headers=headers,
    )
    assert queued.status_code == 202, queued.text
    execution_id = queued.json()["id"]
    detail = client.get(f"/projects/{project_id}/agent-executions/{execution_id}", headers=headers).json()
    assert detail["status"] in {"completed", "partial"}
    assert detail["agentKey"] == "pricing_scout"
    assert detail["input"]["memoryScope"] == "project"
    assert detail["input"]["toolAudit"]["calls"].get("search_sources", 0) >= 1
    assert "call_llm: permission denied" in detail["input"]["toolAudit"]["denied"]
    assert detail["result"]["sources"]
    assert any(event["type"] == "execution.started" for event in detail["events"])
    assert any(event["type"].startswith("execution.") and event["type"] != "execution.started" for event in detail["events"])
    listed = client.get(f"/projects/{project_id}/agent-executions", headers=headers).json()
    assert [item["id"] for item in listed] == [execution_id]

    # Downstream template uses the linked research run's claims honestly.
    run_draft = client.post(f"/projects/{project_id}/research", json={}, headers=headers).json()
    client.post(f"/projects/{project_id}/research/{run_draft['id']}/confirm", headers=headers)
    run_detail = client.get(f"/projects/{project_id}/research/{run_draft['id']}", headers=headers).json()
    assert run_detail["reportAvailable"] is True
    claim_exec = client.post(
        f"/projects/{project_id}/agents/claim_runner/execute",
        json={"inputRunId": run_draft["id"]},
        headers=headers,
    )
    assert claim_exec.status_code == 202, claim_exec.text
    claim_detail = client.get(
        f"/projects/{project_id}/agent-executions/{claim_exec.json()['id']}", headers=headers
    ).json()
    assert claim_detail["input"]["inputRunId"] == run_draft["id"]
    assert claim_detail["result"]["claims"]

    disabled = client.post(
        f"/projects/{project_id}/agents/pricing_scout/versions",
        json={"config": agent_config(enabled=False)},
        headers=headers,
    )
    assert disabled.status_code == 200
    rejected = client.post(
        f"/projects/{project_id}/agents/pricing_scout/execute", headers=headers
    )
    assert rejected.status_code == 422
    assert rejected.json()["error"]["code"] == "agent_policy_violation"

    for method, path in [
        ("GET", f"/projects/{project_id}/agent-executions"),
        ("GET", f"/projects/{project_id}/agent-executions/{execution_id}"),
        ("POST", f"/projects/{project_id}/agent-executions/{execution_id}/cancel"),
        ("POST", f"/projects/{project_id}/agents/pricing_scout/execute"),
    ]:
        assert client.request(method, path, headers=other_headers).status_code == 404
    client.close()

    restarted = make_client(database_url)
    login = restarted.post(
        "/auth/login", json={"email": "founder@example.com", "password": "password123"}
    )
    headers_again = {"Authorization": f"Bearer {login.json()['token']}"}
    reloaded = restarted.get(
        f"/projects/{project_id}/agent-executions/{execution_id}", headers=headers_again
    )
    assert reloaded.status_code == 200
    assert reloaded.json()["result"]["sources"] == detail["result"]["sources"]
    restarted.close()


@pytest.mark.asyncio
async def test_execution_cancel_prevents_later_execution() -> None:
    from app.agent_builder.execution_repository import MemoryAgentExecutionRepository
    from app.agent_builder.repository import MemoryAgentRepository
    from app.agent_builder.service import AgentService
    from app.workspace.repository import MemoryWorkspaceRepository
    from app.workspace.service import WorkspaceService

    from app.workspace.schemas import ProductProfile, ProjectCreate

    workspace = WorkspaceService(MemoryWorkspaceRepository())
    profile = ProductProfile.model_validate({
        "productName": "Demo",
        "productDescription": "A demo product for testing.",
        "targetCustomer": "Testers",
        "region": "India",
        "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
    })
    project = await workspace.create_project("user-1", ProjectCreate(name="P", product_profile=profile))
    agent_repo = MemoryAgentRepository()
    agent_service = AgentService(workspace, agent_repo, AgentRegistry())
    from app.agent_builder.schemas import UserAgentCreate

    await agent_service.create_agent(
        project.id, "user-1", UserAgentCreate.model_validate(agent_config())
    )
    execution_repo = MemoryAgentExecutionRepository()
    manager = AgentExecutionManager(
        workspace, agent_service, RunService(type("Repo", (), {"get": None, "list": None})()), execution_repo
    )
    execution = await manager.create_execution(project.id, "user-1", "pricing_scout")
    assert execution.status == AgentExecutionStatus.QUEUED
    cancelled = await manager.cancel_execution(project.id, "user-1", execution.id)
    assert cancelled.status == AgentExecutionStatus.CANCELLED
    await manager.execute(execution.id, project.id, "user-1")
    final = await manager.get_execution(project.id, "user-1", execution.id)
    assert final.status == AgentExecutionStatus.CANCELLED
    assert final.result is None
