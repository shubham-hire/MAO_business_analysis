"""HTTP integration tests for the workspace API on the real FastAPI app.

These tests exercise JWT auth, request validation, tenant isolation, SQLite
persistence across app restarts, conversation ordering, not-found contracts and
the chat path with injected LLM providers. They complement the unit tests in
`test_workspace.py`.
"""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.providers.protocols import ProviderResponse
from app.workspace.repository import SqlWorkspaceRepository
from app.workspace.schemas import ConversationIntent, IntentClassification
from app.workspace.service import WorkspaceService


def make_client(
    database_url: str, workspace_service: WorkspaceService | None = None
) -> TestClient:
    settings = Settings.from_env(
        {
            "DATABASE_URL": database_url,
            "AUTH_SECRET": "integration-test-secret-integration-test-secret",
            "AUTH_TOKEN_HOURS": "24",
        }
    )
    return TestClient(create_app(settings=settings, workspace_service=workspace_service))


def register(
    client: TestClient, email: str = "founder@example.com", password: str = "password123"
) -> dict[str, str]:
    response = client.post("/auth/register", json={"email": email, "password": password})
    if response.status_code == 409:
        response = client.post("/auth/login", json={"email": email, "password": password})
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
            "competitors": ["Store A", "Store B"],
            "additionalContext": "Focus on tier-2 cities.",
        },
    }


class ScriptedStructuredProvider:
    def __init__(self, intents: list[ConversationIntent]) -> None:
        self.intents = list(intents)
        self.calls: list[dict] = []

    async def generate_structured(
        self, system_prompt, user_content, output_model, *, max_attempts=None
    ):
        self.calls.append({"user": user_content, "max_attempts": max_attempts})
        intent = (
            self.intents.pop(0) if self.intents else ConversationIntent.GENERAL_CONVERSATION
        )
        return ProviderResponse(
            status="available",
            provider="fake-structured",
            value=IntentClassification(intent=intent, confidence=0.9, reason="scripted"),
        )


class RecordingChatProvider:
    def __init__(self, reply: str = "Grounded scripted reply.") -> None:
        self.reply = reply
        self.calls: list[dict] = []

    async def generate_text(self, system_prompt, messages, *, max_tokens=None):
        self.calls.append({"system": system_prompt, "messages": messages})
        return ProviderResponse(status="available", provider="fake-chat", value=self.reply)


def test_workspace_endpoints_require_a_valid_bearer_token(tmp_path) -> None:
    client = make_client(f"sqlite:///{tmp_path}/auth.db")
    headers = register(client)
    created = client.post("/projects", json=project_payload(), headers=headers)
    assert created.status_code == 201
    project_id = created.json()["id"]
    conversation = client.post(
        f"/projects/{project_id}/conversations", json={}, headers=headers
    )
    conversation_id = conversation.json()["id"]

    endpoints = [
        ("GET", "/projects", None),
        ("POST", "/projects", {"name": "No auth"}),
        ("GET", f"/projects/{project_id}", None),
        ("PATCH", f"/projects/{project_id}", {"name": "No auth"}),
        ("GET", f"/projects/{project_id}/conversations", None),
        ("POST", f"/projects/{project_id}/conversations", {}),
        ("GET", f"/projects/{project_id}/conversations/{conversation_id}", None),
        (
            "POST",
            f"/projects/{project_id}/conversations/{conversation_id}/messages",
            {"message": "hello"},
        ),
    ]

    for method, path, body in endpoints:
        missing = client.request(method, path, json=body)
        assert missing.status_code == 401, (method, path)
        assert missing.json()["error"]["code"] == "invalid_credentials"

        invalid = client.request(
            method, path, json=body, headers={"Authorization": "Bearer not-a-valid-jwt"}
        )
        assert invalid.status_code == 401, (method, path)
        assert invalid.json()["error"]["code"] == "invalid_credentials"

    still_there = client.get(f"/projects/{project_id}", headers=headers)
    assert still_there.status_code == 200
    assert still_there.json()["name"] == "Local delivery marketplace"
    detail = client.get(
        f"/projects/{project_id}/conversations/{conversation_id}", headers=headers
    ).json()
    assert detail["messages"] == []


def test_minimal_project_with_empty_profile_fields_persists_across_restart(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path}/minimal.db"
    client = make_client(database_url)
    headers = register(client)

    created = client.post("/projects", json={"name": "  Minimal  "}, headers=headers)
    assert created.status_code == 201, created.text
    project = created.json()
    assert project["name"] == "Minimal"
    assert project["productProfile"] == {
        "productName": None,
        "productDescription": "",
        "targetCustomer": "",
        "region": "",
        "priceRange": None,
        "competitors": [],
        "additionalContext": None,
    }

    patched = client.patch(
        f"/projects/{project['id']}",
        json={
            "productProfile": {
                "productName": "   ",
                "productDescription": "   ",
                "targetCustomer": "   ",
                "region": "  India  ",
                "additionalContext": "   ",
            }
        },
        headers=headers,
    )
    assert patched.status_code == 200, patched.text
    patched_profile = patched.json()["productProfile"]
    assert patched_profile["productName"] is None
    assert patched_profile["productDescription"] == ""
    assert patched_profile["targetCustomer"] == ""
    assert patched_profile["region"] == "India"
    assert patched_profile["additionalContext"] is None
    client.close()

    restarted = make_client(database_url)
    login = restarted.post(
        "/auth/login", json={"email": "founder@example.com", "password": "password123"}
    )
    assert login.status_code == 200
    headers_again = {"Authorization": f"Bearer {login.json()['token']}"}
    loaded = restarted.get(f"/projects/{project['id']}", headers=headers_again)
    assert loaded.status_code == 200
    body = loaded.json()
    assert body["name"] == "Minimal"
    assert body["productProfile"]["region"] == "India"
    assert body["productProfile"]["productDescription"] == ""
    listed = restarted.get("/projects", headers=headers_again).json()
    assert [item["id"] for item in listed] == [project["id"]]


def test_workspace_validation_rejects_bad_requests_without_persisting(tmp_path) -> None:
    client = make_client(f"sqlite:///{tmp_path}/validation.db")
    headers = register(client)

    invalid_projects = [
        {},
        {"name": "   "},
        {"name": "x" * 161},
        {"name": "Valid", "unexpected": True},
        {
            "name": "Valid",
            "productProfile": {
                "priceRange": {"minimum": 500, "maximum": 100, "currency": "INR"}
            },
        },
        {
            "name": "Valid",
            "productProfile": {
                "priceRange": {"minimum": 100, "maximum": 500, "currency": "usd"}
            },
        },
        {
            "name": "Valid",
            "productProfile": {"competitors": [f"Competitor {index}" for index in range(21)]},
        },
        {"name": "Valid", "productProfile": {"productDescription": "x" * 5001}},
        {"name": "Valid", "productProfile": {"targetCustomer": "x" * 501}},
    ]
    for payload in invalid_projects:
        response = client.post("/projects", json=payload, headers=headers)
        assert response.status_code == 422, payload
    assert client.get("/projects", headers=headers).json() == []

    valid = client.post("/projects", json=project_payload(), headers=headers)
    assert valid.status_code == 201
    project_id = valid.json()["id"]

    invalid_updates = [
        {"name": "   "},
        {"unexpected": True},
        {"productProfile": {"priceRange": {"minimum": 999, "maximum": 1, "currency": "INR"}}},
        {"productProfile": {"priceRange": {"minimum": 1, "maximum": 2, "currency": "usd"}}},
        {"productProfile": {"additionalContext": "x" * 3001}},
    ]
    for payload in invalid_updates:
        response = client.patch(f"/projects/{project_id}", json=payload, headers=headers)
        assert response.status_code == 422, payload
    unchanged = client.get(f"/projects/{project_id}", headers=headers).json()
    assert unchanged["name"] == "Local delivery marketplace"
    assert unchanged["productProfile"]["priceRange"] == {
        "minimum": 100,
        "maximum": 500,
        "currency": "INR",
    }

    conversation = client.post(
        f"/projects/{project_id}/conversations", json={}, headers=headers
    )
    assert conversation.status_code == 201
    conversation_id = conversation.json()["id"]
    invalid_conversations = [
        {"title": "x" * 201},
        {"title": 123},
        {"extra": True},
    ]
    for payload in invalid_conversations:
        response = client.post(
            f"/projects/{project_id}/conversations", json=payload, headers=headers
        )
        assert response.status_code == 422, payload

    message_path = (
        f"/projects/{project_id}/conversations/{conversation_id}/messages"
    )
    for payload in [{}, {"message": "   "}, {"message": "x" * 4001}, {"message": "hi", "extra": 1}]:
        response = client.post(message_path, json=payload, headers=headers)
        assert response.status_code == 422, payload

    detail = client.get(
        f"/projects/{project_id}/conversations/{conversation_id}", headers=headers
    ).json()
    assert detail["messages"] == []


def test_conversation_titles_ordering_and_not_found_contract(tmp_path) -> None:
    client = make_client(f"sqlite:///{tmp_path}/conversations.db")
    headers = register(client)
    project = client.post("/projects", json=project_payload(), headers=headers).json()
    project_id = project["id"]
    second_project = client.post(
        "/projects", json=project_payload("Second project"), headers=headers
    ).json()
    second_project_id = second_project["id"]

    custom = client.post(
        f"/projects/{project_id}/conversations",
        json={"title": "  Pricing research  "},
        headers=headers,
    )
    assert custom.status_code == 201
    custom_id = custom.json()["id"]
    assert custom.json()["title"] == "Pricing research"

    time.sleep(0.01)
    default = client.post(f"/projects/{project_id}/conversations", headers=headers)
    assert default.status_code == 201
    default_id = default.json()["id"]
    assert default.json()["title"] == "New conversation"
    listed = client.get(f"/projects/{project_id}/conversations", headers=headers).json()
    assert [item["id"] for item in listed] == [default_id, custom_id]

    research_message = "Research the competitor pricing in India"
    first = client.post(
        f"/projects/{project_id}/conversations/{default_id}/messages",
        json={"message": research_message},
        headers=headers,
    )
    assert first.status_code == 201, first.text
    first_body = first.json()
    assert first_body["intent"] == "new_research_request"
    assert first_body["conversation"]["title"] == research_message
    assert first_body["assistantMessage"]["provider"] == "system"
    assert first_body["researchRun"] is not None
    assert first_body["researchRun"]["status"] == "awaiting_market_confirmation"
    assert "confirmation" in first_body["assistantMessage"]["content"].lower()
    assert [item["id"] for item in client.get(
        f"/projects/{project_id}/conversations", headers=headers
    ).json()] == [default_id, custom_id]

    time.sleep(0.01)
    second = client.post(
        f"/projects/{project_id}/conversations/{custom_id}/messages",
        json={"message": "Hello there"},
        headers=headers,
    )
    assert second.status_code == 201, second.text
    second_body = second.json()
    assert second_body["intent"] == "general_conversation"
    assert second_body["conversation"]["title"] == "Pricing research"
    assert second_body["assistantMessage"]["provider"] == "offline"
    listed = client.get(f"/projects/{project_id}/conversations", headers=headers).json()
    assert [item["id"] for item in listed] == [custom_id, default_id]

    default_detail = client.get(
        f"/projects/{project_id}/conversations/{default_id}", headers=headers
    ).json()
    assert [item["role"] for item in default_detail["messages"]] == ["user", "assistant"]
    assert [item["intent"] for item in default_detail["messages"]] == [
        "new_research_request",
        "new_research_request",
    ]
    assert [item["provider"] for item in default_detail["messages"]] == [None, "system"]
    custom_detail = client.get(
        f"/projects/{project_id}/conversations/{custom_id}", headers=headers
    ).json()
    assert [item["intent"] for item in custom_detail["messages"]] == [
        "general_conversation",
        "general_conversation",
    ]
    assert [item["provider"] for item in custom_detail["messages"]] == [None, "offline"]

    unknown_project = "proj-does-not-exist"
    project_not_found_cases = [
        ("GET", f"/projects/{unknown_project}", None),
        ("PATCH", f"/projects/{unknown_project}", {"name": "New name"}),
        ("GET", f"/projects/{unknown_project}/conversations", None),
        ("POST", f"/projects/{unknown_project}/conversations", {}),
    ]
    for method, path, body in project_not_found_cases:
        response = client.request(method, path, json=body, headers=headers)
        assert response.status_code == 404, (method, path)
        error = response.json()["error"]
        assert error["code"] == "project_not_found"
        assert error["message"]
        assert error["details"] == {}

    conversation_not_found_cases = [
        ("GET", f"/projects/{project_id}/conversations/conv-missing", None),
        (
            "POST",
            f"/projects/{project_id}/conversations/conv-missing/messages",
            {"message": "Hello"},
        ),
        (
            "GET",
            f"/projects/{second_project_id}/conversations/{default_id}",
            None,
        ),
        (
            "POST",
            f"/projects/{second_project_id}/conversations/{default_id}/messages",
            {"message": "Cross-project attempt"},
        ),
    ]
    for method, path, body in conversation_not_found_cases:
        response = client.request(method, path, json=body, headers=headers)
        assert response.status_code == 404, (method, path)
        error = response.json()["error"]
        assert error["code"] == "conversation_not_found"
        assert error["message"]
        assert error["details"] == {}

    # The rejected cross-project message did not append to the conversation.
    default_detail_after = client.get(
        f"/projects/{project_id}/conversations/{default_id}", headers=headers
    ).json()
    assert len(default_detail_after["messages"]) == 2


def test_http_chat_with_injected_providers_persists_and_restarts(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path}/providers.db"
    structured = ScriptedStructuredProvider(
        [ConversationIntent.INFORMATION_QUERY, ConversationIntent.AGENT_CREATION]
    )
    chat = RecordingChatProvider("The saved target customer is independent retailers.")
    service = WorkspaceService(
        SqlWorkspaceRepository(database_url), llm_provider=structured, chat_provider=chat
    )
    client = make_client(database_url, service)
    headers = register(client)

    project = client.post("/projects", json=project_payload(), headers=headers).json()
    project_id = project["id"]
    conversation = client.post(
        f"/projects/{project_id}/conversations", json={}, headers=headers
    ).json()
    conversation_id = conversation["id"]
    messages_path = f"/projects/{project_id}/conversations/{conversation_id}/messages"

    first = client.post(messages_path, json={"message": "Who is this built for?"}, headers=headers)
    assert first.status_code == 201, first.text
    first_body = first.json()
    assert first_body["intent"] == "information_query"
    assert first_body["conversation"]["title"] == "Who is this built for?"
    assert first_body["assistantMessage"]["provider"] == "fake-chat"
    assert first_body["assistantMessage"]["content"] == (
        "The saved target customer is independent retailers."
    )
    assert len(structured.calls) == 1
    assert len(chat.calls) == 1
    assert "PROJECT MEMORY" in chat.calls[0]["system"]
    assert "Independent retailers" in chat.calls[0]["system"]
    assert "No research runs are linked to this project yet." in chat.calls[0]["system"]
    assert chat.calls[0]["messages"][-1] == {
        "role": "user",
        "content": "Who is this built for?",
    }

    second = client.post(
        messages_path, json={"message": "Create a pricing research agent"}, headers=headers
    )
    assert second.status_code == 201, second.text
    second_body = second.json()
    assert second_body["intent"] == "agent_creation"
    assert second_body["assistantMessage"]["provider"] == "system"
    assert "No agent was created" in second_body["assistantMessage"]["content"]
    # Intent classification plus the validated agent-draft proposal attempt.
    assert len(structured.calls) == 3
    assert len(chat.calls) == 1  # chat model is not called for system-handled intents
    client.close()

    restarted = make_client(database_url)
    login = restarted.post(
        "/auth/login", json={"email": "founder@example.com", "password": "password123"}
    )
    assert login.status_code == 200
    headers_again = {"Authorization": f"Bearer {login.json()['token']}"}
    detail = restarted.get(
        f"/projects/{project_id}/conversations/{conversation_id}", headers=headers_again
    )
    assert detail.status_code == 200
    messages = detail.json()["messages"]
    assert [item["role"] for item in messages] == ["user", "assistant", "user", "assistant"]
    assert [item["provider"] for item in messages] == [None, "fake-chat", None, "system"]
    assert messages[1]["content"] == "The saved target customer is independent retailers."
    assert messages[3]["content"] == second_body["assistantMessage"]["content"]
    conversations = restarted.get(
        f"/projects/{project_id}/conversations", headers=headers_again
    ).json()
    assert [item["id"] for item in conversations] == [conversation_id]
    parsed = restarted.get("/projects", headers=headers_again).json()
    assert [item["id"] for item in parsed] == [project_id]
