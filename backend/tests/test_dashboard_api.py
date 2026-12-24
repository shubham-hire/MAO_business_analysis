"""Integration tests for Milestone 3 dashboard HTTP API, edits and rollback."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.providers.offline import StaticFixtureSourceProvider, fixture_source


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
    return TestClient(create_app(settings=settings, source_provider=StaticFixtureSourceProvider(_sources())))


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
            "competitors": ["Store A"],
        },
    }


def complete_research_run(client: TestClient, project_id: str, headers: dict[str, str]) -> str:
    draft = client.post(f"/projects/{project_id}/research", json={}, headers=headers)
    assert draft.status_code == 201, draft.text
    run_id = draft.json()["id"]
    confirmed = client.post(f"/projects/{project_id}/research/{run_id}/confirm", headers=headers)
    assert confirmed.status_code == 202, confirmed.text
    detail = client.get(f"/projects/{project_id}/research/{run_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["reportAvailable"] is True
    return run_id


def test_dashboard_lifecycle_partial_edits_rollback_and_sqlite_restart(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path}/dashboard_api.db"
    client = make_client(database_url)
    headers = register(client)
    other_headers = register(client, "other@example.com")
    project_id = client.post("/projects", json=project_payload(), headers=headers).json()["id"]
    other_project_id = client.post("/projects", json=project_payload(), headers=other_headers).json()["id"]
    run_id = complete_research_run(client, project_id, headers)
    other_run_id = complete_research_run(client, other_project_id, other_headers)

    missing = client.get(f"/projects/{project_id}/dashboard", headers=headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "dashboard_not_found"

    created = client.post(f"/projects/{project_id}/dashboard", json={}, headers=headers)
    assert created.status_code == 201, created.text
    first = created.json()
    assert first["currentVersionNumber"] == 1
    assert first["currentVersion"]["view"]["sourceRunIds"] == [run_id]
    # Offline deterministic extraction produces source summaries (no numeric metrics),
    # so the baseline honestly omits a metrics section rather than inventing numbers.
    assert [section["id"] for section in first["currentVersion"]["view"]["sections"]] == [
        "overview", "evidence", "competitors"
    ]
    assert len(first["versions"]) == 1
    assert client.post(f"/projects/{project_id}/dashboard", json={}, headers=headers).status_code == 409

    edit = client.post(
        f"/projects/{project_id}/dashboard/edits",
        json={
            "baseVersionNumber": 1,
            "summary": "Add founder context",
            "ops": [
                {"op": "set_title", "title": "Founder feasibility view"},
                {
                    "op": "add_widget",
                    "sectionId": "overview",
                    "widget": {
                        "id": "founder-note",
                        "kind": "note",
                        "title": "Decision context",
                        "text": "Focus on independent retailers in India.",
                    },
                },
            ],
        },
        headers=headers,
    )
    assert edit.status_code == 200, edit.text
    second = edit.json()
    assert second["currentVersionNumber"] == 2
    assert second["currentVersion"]["document"]["title"] == "Founder feasibility view"
    second_sections = second["currentVersion"]["view"]["sections"]
    assert second_sections[0]["widgets"][-1]["noteText"] == "Focus on independent retailers in India."
    # Untouched sections and widgets are preserved by partial edits.
    assert [s["id"] for s in second_sections] == [s["id"] for s in first["currentVersion"]["view"]["sections"]]
    assert second_sections[2] == first["currentVersion"]["view"]["sections"][2]

    conflict = client.post(
        f"/projects/{project_id}/dashboard/edits",
        json={"baseVersionNumber": 1, "ops": [{"op": "set_title", "title": "Stale"}]},
        headers=headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "dashboard_version_conflict"

    bad_binding = client.post(
        f"/projects/{project_id}/dashboard/edits",
        json={
            "ops": [
                {
                    "op": "add_widget",
                    "sectionId": "evidence",
                    "widget": {
                        "id": "bad-metric",
                        "kind": "metric_card",
                        "title": "Made up",
                        "runId": run_id,
                        "claimId": "claim-does-not-exist",
                    },
                }
            ]
        },
        headers=headers,
    )
    assert bad_binding.status_code == 422
    assert bad_binding.json()["error"]["code"] == "dashboard_invalid_binding"

    bad_op = client.post(
        f"/projects/{project_id}/dashboard/edits",
        json={"ops": [{"op": "remove_widget", "sectionId": "overview", "widgetId": "missing"}]},
        headers=headers,
    )
    assert bad_op.status_code == 422
    assert bad_op.json()["error"]["code"] == "dashboard_edit_invalid"
    assert client.get(f"/projects/{project_id}/dashboard", headers=headers).json()["currentVersionNumber"] == 2

    cross_tenant_edit = client.post(
        f"/projects/{project_id}/dashboard/edits",
        json={
            "ops": [
                {
                    "op": "add_widget",
                    "sectionId": "overview",
                    "widget": {
                        "id": "foreign-gap",
                        "kind": "gap_list",
                        "title": "Foreign run",
                        "runId": other_run_id,
                    },
                }
            ]
        },
        headers=headers,
    )
    assert cross_tenant_edit.status_code == 422
    assert cross_tenant_edit.json()["error"]["code"] == "dashboard_invalid_binding"

    restored = client.post(
        f"/projects/{project_id}/dashboard/rollback",
        json={"versionNumber": 1},
        headers=headers,
    )
    assert restored.status_code == 200, restored.text
    third = restored.json()
    assert third["currentVersionNumber"] == 3
    assert third["currentVersion"]["restoredFromVersionNumber"] == 1
    version_one = client.get(f"/projects/{project_id}/dashboard/versions/1", headers=headers).json()
    assert third["currentVersion"]["document"] == version_one["document"]
    assert third["currentVersion"]["view"] == version_one["view"]
    assert [item["versionNumber"] for item in third["versions"]] == [3, 2, 1]

    for method, path, payload in [
        ("GET", f"/projects/{project_id}/dashboard", None),
        ("POST", f"/projects/{project_id}/dashboard", {}),
        ("POST", f"/projects/{project_id}/dashboard/edits", {"ops": [{"op": "set_title", "title": "Hijack"}]}),
        ("POST", f"/projects/{project_id}/dashboard/rollback", {"versionNumber": 1}),
        ("GET", f"/projects/{project_id}/dashboard/versions/1", None),
    ]:
        assert client.request(method, path, json=payload, headers=other_headers).status_code == 404
    assert client.get(f"/projects/{other_project_id}/dashboard", headers=other_headers).status_code == 404
    client.close()

    restarted = make_client(database_url)
    login = restarted.post(
        "/auth/login", json={"email": "founder@example.com", "password": "password123"}
    )
    headers_again = {"Authorization": f"Bearer {login.json()['token']}"}
    reloaded = restarted.get(f"/projects/{project_id}/dashboard", headers=headers_again)
    assert reloaded.status_code == 200
    assert reloaded.json()["currentVersionNumber"] == 3
    assert reloaded.json()["currentVersion"]["document"] == version_one["document"]
    restarted.close()


def test_dashboard_requires_linked_terminal_run(tmp_path) -> None:
    client = make_client(f"sqlite:///{tmp_path}/dashboard_empty.db")
    headers = register(client)
    project_id = client.post("/projects", json=project_payload(), headers=headers).json()["id"]
    other_project_id = client.post("/projects", json=project_payload(), headers=headers).json()["id"]

    no_run = client.post(f"/projects/{project_id}/dashboard", json={}, headers=headers)
    assert no_run.status_code == 422
    assert no_run.json()["error"]["code"] == "dashboard_no_evidence_run"

    own_draft = client.post(f"/projects/{project_id}/research", json={}, headers=headers).json()
    pending = client.post(
        f"/projects/{project_id}/dashboard",
        json={"runId": own_draft["id"]},
        headers=headers,
    )
    assert pending.status_code == 422
    assert pending.json()["error"]["code"] == "dashboard_no_evidence_run"

    other_draft = client.post(f"/projects/{other_project_id}/research", json={}, headers=headers).json()
    cross_project = client.post(
        f"/projects/{project_id}/dashboard",
        json={"runId": other_draft["id"]},
        headers=headers,
    )
    assert cross_project.status_code == 404
    assert cross_project.json()["error"]["code"] == "dashboard_not_found"

    run_id = complete_research_run(client, other_project_id, headers)
    foreign = client.post(
        f"/projects/{project_id}/dashboard",
        json={"runId": run_id},
        headers=headers,
    )
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "dashboard_not_found"
    client.close()
