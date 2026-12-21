"""Tests for Milestone 1 workspace foundation: projects, conversations, chat."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app
from app.providers.protocols import ProviderResponse
from app.workspace.chat import classify_intent_rules
from app.workspace.context import (
    build_rolling_summary,
    format_project_memory,
    select_recent_messages,
)
from app.workspace.repository import MemoryWorkspaceRepository, SqlWorkspaceRepository
from app.workspace.schemas import (
    ChatRequest,
    ConversationIntent,
    IntentClassification,
    Message,
    ProductProfile,
    ProjectCreate,
    ProjectUpdate,
)
from app.workspace.service import ConversationNotFound, ProjectNotFound, WorkspaceService


def register_headers(client: TestClient, email: str = "founder@example.com", password: str = "password123") -> dict[str, str]:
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


class FakeStructuredProvider:
    def __init__(self, intent: ConversationIntent, *, fail: bool = False) -> None:
        self.intent = intent
        self.fail = fail
        self.calls: list[dict] = []

    async def generate_structured(self, system_prompt, user_content, output_model, *, max_attempts=None):
        self.calls.append({"system": system_prompt, "user": user_content, "max_attempts": max_attempts})
        if self.fail:
            return ProviderResponse(status="failed", provider="fake", value=None, warning="down", error_code="fake_down")
        return ProviderResponse(
            status="available",
            provider="fake",
            value=IntentClassification(intent=self.intent, confidence=0.92, reason="test"),
        )


class FakeChatProvider:
    def __init__(self, reply: str | None = "Stored answer.", *, fail: bool = False, raise_error: bool = False) -> None:
        self.reply = reply
        self.fail = fail
        self.raise_error = raise_error
        self.calls: list[dict] = []

    async def generate_text(self, system_prompt, messages, *, max_tokens=None):
        self.calls.append({"system": system_prompt, "messages": messages})
        if self.raise_error:
            raise RuntimeError("provider exploded with secret token")
        if self.fail or self.reply is None:
            return ProviderResponse(status="failed", provider="fake", value=None, warning="down", error_code="fake_down")
        return ProviderResponse(status="available", provider="fake", value=self.reply)


def _message(role: str, content: str, minutes: int = 0) -> Message:
    return Message(
        id=f"msg-{role}-{minutes}",
        conversation_id="conv-1",
        role=role,
        content=content,
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=minutes),
    )


def test_workspace_schema_validation_and_camel_case() -> None:
    create = ProjectCreate.model_validate(project_payload())
    assert create.product_profile is not None
    assert create.product_profile.target_customer == "Independent retailers"
    assert create.product_profile.competitors == ["Store A", "Store B"]

    with pytest.raises(ValidationError):
        ProjectCreate.model_validate({"name": "   "})
    with pytest.raises(ValidationError):
        ChatRequest.model_validate({"message": "   "})
    with pytest.raises(ValidationError):
        ProjectCreate.model_validate({"name": "Valid", "unexpected": True})

    profile = ProductProfile(competitors=[" Store A ", "store a", "", "Store B"])
    assert profile.competitors == ["Store A", "Store B"]


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("What do you know about my product?", ConversationIntent.INFORMATION_QUERY),
        ("Summarize my project profile", ConversationIntent.INFORMATION_QUERY),
        ("Do a feasibility study for my product idea", ConversationIntent.NEW_RESEARCH_REQUEST),
        ("Research the competitor pricing in India", ConversationIntent.NEW_RESEARCH_REQUEST),
        ("Please analyze customer demand in this market", ConversationIntent.NEW_RESEARCH_REQUEST),
        ("Add a pricing comparison section to the dashboard", ConversationIntent.DASHBOARD_MODIFICATION),
        ("Remove the risks section from my dashboard", ConversationIntent.DASHBOARD_MODIFICATION),
        ("Create a pricing research agent", ConversationIntent.AGENT_CREATION),
        ("Edit my pricing agent to be stricter", ConversationIntent.AGENT_MODIFICATION),
        ("Run my pricing agent", ConversationIntent.AGENT_EXECUTION),
        ("Show me my agents", ConversationIntent.AGENT_REGISTRY_QUERY),
        ("Show the agent registry", ConversationIntent.AGENT_REGISTRY_QUERY),
        ("Hello, how are you?", ConversationIntent.GENERAL_CONVERSATION),
        ("Thanks for the help", ConversationIntent.GENERAL_CONVERSATION),
    ],
)
def test_rule_intent_classifier(message: str, expected: ConversationIntent) -> None:
    assert classify_intent_rules(message) == expected


def test_context_window_and_rolling_summary_are_bounded() -> None:
    messages = [_message("user" if index % 2 == 0 else "assistant", f"Message {index} " + "x" * 80, index) for index in range(20)]

    summary = build_rolling_summary(messages, keep_recent=8, max_chars=500)
    assert len(summary) <= 500
    assert "Message 0" not in summary  # oldest lines fall out of the budget
    assert "User:" in summary and "Assistant:" in summary
    assert "Message 11" in summary  # last message outside the recent window is kept

    recent = select_recent_messages(messages, limit=8, max_chars=300)
    assert 0 < len(recent) <= 8
    assert sum(len(message.content) for message in recent) <= 300
    # Chronological order is preserved.
    assert [message.created_at for message in recent] == sorted(message.created_at for message in recent)
    assert recent[-1].content.startswith("Message 19")

    empty = build_rolling_summary(messages[:4], keep_recent=8)
    assert empty == ""


def test_project_memory_is_explicit_about_missing_research_memory() -> None:
    from app.workspace.schemas import Project

    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    project = Project(
        id="proj-1",
        organization_id="org-user-1",
        name="Delivery marketplace",
        product_profile=ProductProfile(
            product_description="Local delivery marketplace.",
            target_customer="Independent retailers",
            region="India",
        ),
        created_at=timestamp,
        updated_at=timestamp,
    )
    memory = format_project_memory(project)
    assert "Project: Delivery marketplace" in memory
    assert "Target customer: Independent retailers" in memory
    assert "Not captured yet" in memory
    assert "No research runs are linked to this project yet." in memory


@pytest.mark.asyncio
async def test_memory_workspace_isolates_tenants() -> None:
    repository = MemoryWorkspaceRepository()
    service = WorkspaceService(repository)
    alice, bob = "user-alice", "user-bob"

    project = await service.create_project(alice, ProjectCreate.model_validate(project_payload()))
    conversation = await service.create_conversation(project.id, alice)

    assert [item.id for item in await service.list_projects(alice)] == [project.id]
    assert await service.list_projects(bob) == []

    with pytest.raises(ProjectNotFound):
        await service.get_project(project.id, bob)
    with pytest.raises(ProjectNotFound):
        await service.update_project(project.id, bob, ProjectUpdate(name="Hijacked"))
    with pytest.raises(ProjectNotFound):
        await service.list_conversations(project.id, bob)
    with pytest.raises(ProjectNotFound):
        await service.create_conversation(project.id, bob)
    with pytest.raises(ConversationNotFound):
        await service.get_conversation_detail(project.id, conversation.id, bob)
    with pytest.raises(ProjectNotFound):
        await service.send_message(project.id, conversation.id, bob, ChatRequest(message="hello"))
    with pytest.raises(ConversationNotFound):
        await service.get_conversation_detail("other-project", conversation.id, alice)


@pytest.mark.asyncio
async def test_offline_chat_persists_turns_and_uses_saved_profile() -> None:
    repository = MemoryWorkspaceRepository()
    service = WorkspaceService(repository)
    user = "user-1"

    project = await service.create_project(user, ProjectCreate.model_validate(project_payload()))
    conversation = await service.create_conversation(project.id, user)

    info = await service.send_message(
        project.id,
        conversation.id,
        user,
        ChatRequest(message="What do you know about my product?"),
    )
    assert info.intent == ConversationIntent.INFORMATION_QUERY
    assert info.user_message.intent == ConversationIntent.INFORMATION_QUERY
    assert info.assistant_message.provider == "offline"
    assert "Independent retailers" in info.assistant_message.content
    assert "India" in info.assistant_message.content
    assert "No research runs are linked" in info.assistant_message.content
    assert info.conversation.title == "What do you know about my product?"

    research = await service.send_message(
        project.id,
        conversation.id,
        user,
        ChatRequest(message="Research the competitor pricing in India"),
    )
    assert research.intent == ConversationIntent.NEW_RESEARCH_REQUEST
    assert research.assistant_message.provider == "system"
    assert "isn't available yet" in research.assistant_message.content
    assert "No dashboard changes were made" not in research.assistant_message.content
    assert research.conversation.title == "What do you know about my product?"  # title kept after first turn

    detail = await service.get_conversation_detail(project.id, conversation.id, user)
    assert [message.role for message in detail.messages] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert [message.content for message in detail.messages][0] == "What do you know about my product?"
    assert detail.conversation.id == conversation.id


@pytest.mark.asyncio
async def test_chat_uses_llm_for_intent_and_reply() -> None:
    repository = MemoryWorkspaceRepository()
    structured = FakeStructuredProvider(ConversationIntent.INFORMATION_QUERY)
    chat = FakeChatProvider("The saved target customer is independent retailers.")
    service = WorkspaceService(repository, llm_provider=structured, chat_provider=chat)
    user = "user-1"

    project = await service.create_project(user, ProjectCreate.model_validate(project_payload()))
    conversation = await service.create_conversation(project.id, user, None)
    response = await service.send_message(
        project.id, conversation.id, user, ChatRequest(message="Who is this built for?")
    )

    assert response.intent == ConversationIntent.INFORMATION_QUERY
    assert response.assistant_message.provider == "fake"
    assert response.assistant_message.content == "The saved target customer is independent retailers."
    assert structured.calls[0]["max_attempts"] == 1
    assert "PROJECT MEMORY" in chat.calls[0]["system"]
    assert "Independent retailers" in chat.calls[0]["system"]
    assert "No research runs are linked" in chat.calls[0]["system"]
    assert "Never invent" in chat.calls[0]["system"]
    assert chat.calls[0]["messages"][-1] == {"role": "user", "content": "Who is this built for?"}


@pytest.mark.asyncio
async def test_chat_falls_back_honestly_when_providers_fail() -> None:
    repository = MemoryWorkspaceRepository()
    structured = FakeStructuredProvider(ConversationIntent.GENERAL_CONVERSATION, fail=True)
    chat = FakeChatProvider(fail=True)
    service = WorkspaceService(repository, llm_provider=structured, chat_provider=chat)
    user = "user-1"

    project = await service.create_project(user, ProjectCreate.model_validate(project_payload()))
    conversation = await service.create_conversation(project.id, user)

    info = await service.send_message(
        project.id, conversation.id, user, ChatRequest(message="Tell me about my project")
    )
    assert info.intent == ConversationIntent.INFORMATION_QUERY  # keyword fallback after LLM failure
    assert info.assistant_message.provider == "offline"
    assert "live model is unavailable" in info.assistant_message.content
    assert "Independent retailers" in info.assistant_message.content

    raising_chat = FakeChatProvider(raise_error=True)
    service_raising = WorkspaceService(repository, llm_provider=None, chat_provider=raising_chat)
    general = await service_raising.send_message(
        project.id, conversation.id, user, ChatRequest(message="Hello there")
    )
    assert general.intent == ConversationIntent.GENERAL_CONVERSATION
    assert general.assistant_message.provider == "offline"
    assert "secret token" not in general.assistant_message.content
    assert "couldn't reach the live model" in general.assistant_message.content

    detail = await service.get_conversation_detail(project.id, conversation.id, user)
    assert len(detail.messages) == 4


@pytest.mark.asyncio
async def test_sql_workspace_persists_across_restarts_and_updates_profile(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path}/workspace.db"
    service = WorkspaceService(SqlWorkspaceRepository(database_url))
    user = "user-1"

    project = await service.create_project(user, ProjectCreate.model_validate(project_payload()))
    updated = await service.update_project(
        project.id,
        user,
        ProjectUpdate(name="Delivery marketplace v2", product_profile=ProductProfile(
            product_name="Delivery v2",
            product_description="Updated description.",
            target_customer="Corner shops",
            region="India",
            competitors=["Store C"],
        )),
    )
    assert updated.name == "Delivery marketplace v2"
    assert updated.organization_id == project.organization_id

    conversation = await service.create_conversation(project.id, user, None)
    await service.send_message(project.id, conversation.id, user, ChatRequest(message="Tell me about my profile"))

    # A fresh repository instance reads the persisted data.
    restarted = WorkspaceService(SqlWorkspaceRepository(database_url))
    loaded = await restarted.get_project(project.id, user)
    assert loaded.name == "Delivery marketplace v2"
    assert loaded.product_profile.target_customer == "Corner shops"
    assert loaded.product_profile.competitors == ["Store C"]
    assert loaded.product_profile.price_range is None
    conversations = await restarted.list_conversations(project.id, user)
    assert [item.id for item in conversations] == [conversation.id]
    detail = await restarted.get_conversation_detail(project.id, conversation.id, user)
    assert len(detail.messages) == 2
    assert detail.messages[1].role == "assistant"
    assert detail.conversation.title == "Tell me about my profile"

    other = WorkspaceService(SqlWorkspaceRepository(database_url))
    assert await other.list_projects("user-other") == []
    with pytest.raises(ProjectNotFound):
        await other.get_project(project.id, "user-other")
    with pytest.raises(ConversationNotFound):
        await other.get_conversation_detail(project.id, conversation.id, "user-other")


def make_workspace_client(database_url: str = "sqlite:///:memory:") -> TestClient:
    settings = Settings.from_env({"DATABASE_URL": database_url})
    return TestClient(create_app(settings=settings))


def test_http_workspace_flow_and_tenant_isolation(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path}/api.db"
    client = make_workspace_client(database_url)
    alice = register_headers(client, "alice@example.com")
    bob = register_headers(client, "bob@example.com")

    # Auth is required everywhere in the workspace API.
    assert client.get("/projects").status_code == 401
    assert client.post("/projects", json={"name": "Nope"}).status_code == 401

    created = client.post("/projects", json=project_payload(), headers=alice)
    assert created.status_code == 201, created.text
    project = created.json()
    assert project["name"] == "Local delivery marketplace"
    assert project["productProfile"]["targetCustomer"] == "Independent retailers"
    assert project["organizationId"].startswith("org-")
    project_id = project["id"]

    listed = client.get("/projects", headers=alice)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [project_id]
    assert client.get("/projects", headers=bob).json() == []

    # Bob cannot see or touch Alice's project or its conversations.
    assert client.get(f"/projects/{project_id}", headers=bob).status_code == 404
    assert client.patch(f"/projects/{project_id}", json={"name": "Mine"}, headers=bob).status_code == 404
    assert client.get(f"/projects/{project_id}/conversations", headers=bob).status_code == 404
    assert client.post(f"/projects/{project_id}/conversations", json={}, headers=bob).status_code == 404

    patched = client.patch(
        f"/projects/{project_id}",
        json={"productProfile": {
            "productName": "Local delivery marketplace",
            "productDescription": "Updated profile.",
            "targetCustomer": "Corner shops",
            "region": "India",
            "priceRange": {"minimum": 50, "maximum": 200, "currency": "INR"},
            "competitors": ["Store A"],
        }},
        headers=alice,
    )
    assert patched.status_code == 200
    assert patched.json()["productProfile"]["targetCustomer"] == "Corner shops"
    assert patched.json()["productProfile"]["priceRange"]["currency"] == "INR"

    conversation_response = client.post(
        f"/projects/{project_id}/conversations", json={}, headers=alice
    )
    assert conversation_response.status_code == 201
    conversation = conversation_response.json()
    assert conversation["title"] == "New conversation"
    conversation_id = conversation["id"]

    conversations = client.get(f"/projects/{project_id}/conversations", headers=alice).json()
    assert [item["id"] for item in conversations] == [conversation_id]

    detail = client.get(
        f"/projects/{project_id}/conversations/{conversation_id}", headers=alice
    ).json()
    assert detail["messages"] == []

    sent = client.post(
        f"/projects/{project_id}/conversations/{conversation_id}/messages",
        json={"message": "What do you know about my product?"},
        headers=alice,
    )
    assert sent.status_code == 201, sent.text
    body = sent.json()
    assert body["intent"] == "information_query"
    assert body["conversation"]["title"] == "What do you know about my product?"
    assert body["userMessage"]["role"] == "user"
    assert body["assistantMessage"]["role"] == "assistant"
    assert body["assistantMessage"]["provider"] == "offline"
    assert "Corner shops" in body["assistantMessage"]["content"]

    # Bob cannot read or post into Alice's conversation.
    assert client.get(
        f"/projects/{project_id}/conversations/{conversation_id}", headers=bob
    ).status_code == 404
    assert client.post(
        f"/projects/{project_id}/conversations/{conversation_id}/messages",
        json={"message": "Hello"},
        headers=bob,
    ).status_code == 404

    # Blank messages are rejected before any persistence happens.
    invalid = client.post(
        f"/projects/{project_id}/conversations/{conversation_id}/messages",
        json={"message": "   "},
        headers=alice,
    )
    assert invalid.status_code == 422

    after = client.get(
        f"/projects/{project_id}/conversations/{conversation_id}", headers=alice
    ).json()
    assert [message["role"] for message in after["messages"]] == ["user", "assistant"]

    # A new app instance over the same database still serves the data.
    restarted = make_workspace_client(database_url)
    login = restarted.post("/auth/login", json={"email": "alice@example.com", "password": "password123"})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['token']}"}
    persisted = restarted.get(f"/projects/{project_id}/conversations/{conversation_id}", headers=headers)
    assert persisted.status_code == 200
    assert len(persisted.json()["messages"]) == 2
