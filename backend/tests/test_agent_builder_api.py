"""Contracts and HTTP integration tests for the persistent user agent registry."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.agent_builder.schemas import UserAgentConfig
from app.agent_builder.service import AgentPolicyError, validate_config
from app.config import Settings
from app.main import create_app
from app.research.registry import BUILT_IN_AGENTS, AgentRegistry
from app.research.schemas import AgentPermission, AgentTemplate, TaskBudget


def valid_config(**overrides) -> dict:
    builtin = next(item for item in BUILT_IN_AGENTS if item.template == AgentTemplate.MARKET_RESEARCH)
    payload = {
        "key": "pricing_scout",
        "name": "Pricing Scout",
        "description": "Collects public pricing signals for independent retailers.",
        "template": "market_research",
        "capabilities": ["  Pricing Research ", "pricing_research", "source_collection"],
        "focusTerms": ["  India pricing  ", "India pricing", "subscription fees"],
        "permissions": [permission.value for permission in builtin.permissions],
        "defaultBudget": builtin.default_budget.model_dump(by_alias=True),
        "maxBudget": builtin.max_budget.model_dump(by_alias=True),
        "maxRetries": 1,
        "memoryScope": "project",
        "enabled": True,
    }
    payload.update(overrides)
    return payload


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


def test_user_agent_schema_normalizes_and_forbids_unknown_fields() -> None:
    config = UserAgentConfig.model_validate(valid_config())
    assert config.capabilities == ["pricing_research", "source_collection"]
    assert config.focus_terms == ["India pricing", "subscription fees"]
    assert config.model_dump(by_alias=True)["memoryScope"] == "project"

    with pytest.raises(ValidationError):
        UserAgentConfig.model_validate({**valid_config(), "code": "import os"})
    with pytest.raises(ValidationError):
        UserAgentConfig.model_validate({**valid_config(), "permissions": ["delete_all_data"]})
    with pytest.raises(ValidationError):
        UserAgentConfig.model_validate({**valid_config(), "capabilities": ["bad-tag!"]})
    with pytest.raises(ValidationError):
        UserAgentConfig.model_validate({
            **valid_config(),
            "defaultBudget": {**valid_config()["defaultBudget"], "maxQueries": 99},
        })


def test_user_agent_policy_enforces_registry_caps_and_reserved_keys() -> None:
    cfg = UserAgentConfig.model_validate(valid_config())
    validate_config(cfg, AgentRegistry())

    with pytest.raises(AgentPolicyError, match="reserved"):
        validate_config(cfg.model_copy(update={"key": "market_specialist"}))
    with pytest.raises(AgentPolicyError, match="exceed"):
        validate_config(cfg.model_copy(update={
            "max_budget": TaskBudget(
                max_iterations=3, max_queries=12, max_model_calls=8, max_sources=30, timeout_seconds=240.0
            ).model_copy(update={"max_queries": 20})
        }))
    with pytest.raises(AgentPolicyError, match="Required"):
        validate_config(cfg.model_copy(update={
            "permissions": [AgentPermission.CALL_LLM]
        }))
    with pytest.raises(AgentPolicyError, match="maxRetries"):
        validate_config(cfg.model_copy(update={"max_retries": 2}))


def test_agent_registry_lifecycle_versions_rollback_and_sqlite_restart(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path}/agents.db"
    client = make_client(database_url)
    headers = register(client)
    other_headers = register(client, "other@example.com")
    project_id = client.post("/projects", json=project_payload(), headers=headers).json()["id"]
    second_project_id = client.post("/projects", json=project_payload(), headers=headers).json()["id"]
    other_project_id = client.post("/projects", json=project_payload(), headers=other_headers).json()["id"]

    assert client.get(f"/projects/{project_id}/agents", headers=headers).json() == []

    created = client.post(f"/projects/{project_id}/agents", json=valid_config(), headers=headers)
    assert created.status_code == 201, created.text
    first = created.json()
    assert first["key"] == "pricing_scout"
    assert first["currentVersionNumber"] == 1
    assert first["inputFields"] and first["outputFields"]
    assert first["currentVersion"]["config"]["focusTerms"] == ["India pricing", "subscription fees"]
    assert client.post(f"/projects/{project_id}/agents", json=valid_config(), headers=headers).status_code == 409

    reserved = client.post(
        f"/projects/{project_id}/agents",
        json=valid_config(key="market_specialist"),
        headers=headers,
    )
    assert reserved.status_code == 422
    assert reserved.json()["error"]["code"] == "agent_policy_violation"

    over_cap = client.post(
        f"/projects/{project_id}/agents",
        json=valid_config(key="too_big", maxBudget={
            "maxIterations": 5, "maxQueries": 20, "maxModelCalls": 10,
            "maxSources": 50, "timeoutSeconds": 300.0,
        }),
        headers=headers,
    )
    assert over_cap.status_code == 422
    assert over_cap.json()["error"]["code"] == "agent_policy_violation"

    # Organization-scoped reuse across the owner's projects.
    listed = client.get(f"/projects/{second_project_id}/agents", headers=headers).json()
    assert [item["key"] for item in listed] == ["pricing_scout"]

    edited = client.post(
        f"/projects/{project_id}/agents/pricing_scout/versions",
        json={
            "baseVersionNumber": 1,
            "changeSummary": "Disable model calls",
            "config": valid_config(permissions=[
                "search_sources", "read_claims", "write_artifacts"
            ]),
        },
        headers=headers,
    )
    assert edited.status_code == 200, edited.text
    second = edited.json()
    assert second["currentVersionNumber"] == 2
    assert "call_llm" not in second["currentVersion"]["config"]["permissions"]
    assert second["versions"][0]["versionNumber"] == 2

    conflict = client.post(
        f"/projects/{project_id}/agents/pricing_scout/versions",
        json={"baseVersionNumber": 1, "config": valid_config()},
        headers=headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "agent_version_conflict"

    immutable_key = client.post(
        f"/projects/{project_id}/agents/pricing_scout/versions",
        json={"config": valid_config(key="renamed")},
        headers=headers,
    )
    assert immutable_key.status_code == 422

    restored = client.post(
        f"/projects/{project_id}/agents/pricing_scout/rollback",
        json={"versionNumber": 1},
        headers=headers,
    )
    assert restored.status_code == 200, restored.text
    third = restored.json()
    assert third["currentVersionNumber"] == 3
    assert third["currentVersion"]["restoredFromVersionNumber"] == 1
    version_one = client.get(
        f"/projects/{project_id}/agents/pricing_scout/versions/1", headers=headers
    ).json()
    assert third["currentVersion"]["config"] == version_one["config"]

    for method, path, payload in [
        ("GET", f"/projects/{project_id}/agents", None),
        ("POST", f"/projects/{project_id}/agents", valid_config()),
        ("GET", f"/projects/{project_id}/agents/pricing_scout", None),
        ("POST", f"/projects/{project_id}/agents/pricing_scout/versions", {"config": valid_config()}),
        ("POST", f"/projects/{project_id}/agents/pricing_scout/rollback", {"versionNumber": 1}),
        ("GET", f"/projects/{project_id}/agents/pricing_scout/versions/1", None),
    ]:
        assert client.request(method, path, json=payload, headers=other_headers).status_code == 404
    assert client.get(f"/projects/{other_project_id}/agents", headers=other_headers).json() == []
    client.close()

    restarted = make_client(database_url)
    login = restarted.post(
        "/auth/login", json={"email": "founder@example.com", "password": "password123"}
    )
    headers_again = {"Authorization": f"Bearer {login.json()['token']}"}
    reloaded = restarted.get(f"/projects/{project_id}/agents/pricing_scout", headers=headers_again)
    assert reloaded.status_code == 200
    assert reloaded.json()["currentVersionNumber"] == 3
    assert reloaded.json()["currentVersion"]["config"] == version_one["config"]
    restarted.close()
