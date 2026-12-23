"""Tests for Milestone 1 workspace foundation: projects, conversations, chat."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app
from app.providers.protocols import ProviderResponse
from app.workspace.chat import classify_intent, classify_intent_rules, generate_reply
from app.workspace.context import (
    build_context,
    build_rolling_summary,
    format_project_memory,
    select_recent_messages,
)
from app.workspace.repository import MemoryWorkspaceRepository, SqlWorkspaceRepository
from app.workspace.schemas import (
    ChatRequest,
    Conversation,
    ConversationCreate,
    ConversationIntent,
    IntentClassification,
    Message,
    ProductProfile,
    Project,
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
        ("What do you know from the research?", ConversationIntent.INFORMATION_QUERY),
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
    bob_project_get = client.get(f"/projects/{project_id}", headers=bob)
    assert bob_project_get.status_code == 404
    assert bob_project_get.json()["error"]["code"] == "project_not_found"
    bob_project_patch = client.patch(
        f"/projects/{project_id}", json={"name": "Mine"}, headers=bob
    )
    assert bob_project_patch.status_code == 404
    assert bob_project_patch.json()["error"]["code"] == "project_not_found"
    bob_conversations_list = client.get(
        f"/projects/{project_id}/conversations", headers=bob
    )
    assert bob_conversations_list.status_code == 404
    assert bob_conversations_list.json()["error"]["code"] == "project_not_found"
    bob_conversations_create = client.post(
        f"/projects/{project_id}/conversations", json={}, headers=bob
    )
    assert bob_conversations_create.status_code == 404
    assert bob_conversations_create.json()["error"]["code"] == "project_not_found"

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
    bob_detail = client.get(
        f"/projects/{project_id}/conversations/{conversation_id}", headers=bob
    )
    assert bob_detail.status_code == 404
    assert bob_detail.json()["error"]["code"] == "conversation_not_found"
    bob_message = client.post(
        f"/projects/{project_id}/conversations/{conversation_id}/messages",
        json={"message": "Hello"},
        headers=bob,
    )
    assert bob_message.status_code == 404
    # The project is checked first, so Bob only learns that the project is not visible.
    assert bob_message.json()["error"]["code"] == "project_not_found"

    # Bob's own project cannot be used to reach Alice's conversation in either direction.
    bob_project_response = client.post(
        "/projects", json={"name": "Bob project"}, headers=bob
    )
    assert bob_project_response.status_code == 201
    bob_project = bob_project_response.json()
    assert bob_project["organizationId"] != project["organizationId"]
    assert [item["id"] for item in client.get("/projects", headers=bob).json()] == [
        bob_project["id"]
    ]
    assert client.get(f"/projects/{bob_project['id']}", headers=alice).status_code == 404
    assert (
        client.get(
            f"/projects/{bob_project['id']}/conversations/{conversation_id}", headers=alice
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/projects/{bob_project['id']}/conversations/{conversation_id}", headers=bob
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/projects/{bob_project['id']}/conversations/{conversation_id}/messages",
            json={"message": "Mixed"},
            headers=bob,
        ).status_code
        == 404
    )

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


# ---------------------------------------------------------------------------
# Form and schema contract coverage
# ---------------------------------------------------------------------------


def test_product_profile_trims_and_keeps_required_text_fields() -> None:
    profile = ProductProfile.model_validate(
        {
            "productName": "   ",
            "productDescription": "  A saved description.  ",
            "targetCustomer": "   ",
            "region": "  India  ",
            "competitors": ["  Store A ", "store a", "", "   ", "Store B"],
            "additionalContext": "   ",
        }
    )

    assert profile.product_name is None
    assert profile.product_description == "A saved description."
    assert profile.target_customer == ""
    assert profile.region == "India"
    assert profile.competitors == ["Store A", "Store B"]
    assert profile.additional_context is None
    dumped = profile.model_dump(by_alias=True)
    assert dumped["productDescription"] == "A saved description."
    assert dumped["targetCustomer"] == ""
    assert dumped["region"] == "India"


@pytest.mark.parametrize(
    "payload",
    [
        {"priceRange": {"minimum": 10, "maximum": 5, "currency": "INR"}},
        {"priceRange": {"minimum": -1, "maximum": 5, "currency": "INR"}},
        {"priceRange": {"minimum": 10, "maximum": 50, "currency": "inr"}},
        {"priceRange": {"minimum": 10, "maximum": 50, "currency": "US"}},
        {"competitors": [f"Competitor {index}" for index in range(21)]},
        {"unknownField": True},
    ],
)
def test_product_profile_rejects_out_of_contract_payloads(payload: dict) -> None:
    with pytest.raises(ValidationError):
        ProductProfile.model_validate(payload)


def test_workspace_payload_length_limits_and_title_trimming() -> None:
    with pytest.raises(ValidationError):
        ProjectCreate.model_validate({"name": "x" * 161})
    with pytest.raises(ValidationError):
        ProjectUpdate.model_validate({"name": "   "})
    with pytest.raises(ValidationError):
        ChatRequest.model_validate({"message": "x" * 4001})
    with pytest.raises(ValidationError):
        IntentClassification.model_validate({"intent": "information_query", "confidence": 1.1})
    with pytest.raises(ValidationError):
        ConversationCreate.model_validate({"title": "x" * 201})

    assert ConversationCreate.model_validate({"title": "  Pricing plan  "}).title == "Pricing plan"
    assert ConversationCreate.model_validate({"title": "   "}).title is None
    assert ConversationCreate.model_validate({}).title is None
    assert ChatRequest.model_validate({"message": "  hello  "}).message == "hello"


# ---------------------------------------------------------------------------
# Context window unit coverage
# ---------------------------------------------------------------------------


def test_context_selection_ignores_system_and_blank_messages_and_truncates() -> None:
    messages = [
        _message("system", "internal notice", 0),
        _message("user", "   ", 1),
        _message("assistant", "a" * 3000, 2),
        _message("user", "latest question", 3),
    ]

    recent = select_recent_messages(messages, limit=2, max_chars=120)

    assert [message.role for message in recent] == ["assistant", "user"]
    assert recent[0].content == ("a" * 104) + "…"
    assert len(recent[0].content) == 105
    assert recent[1].content == "latest question"
    assert sum(len(message.content) for message in recent) == 120

    latest_only = select_recent_messages(messages, limit=1, max_chars=120)
    assert [message.content for message in latest_only] == ["latest question"]


def test_build_context_pairs_summary_with_recent_window() -> None:
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    conversation = Conversation(
        id="conv-1",
        project_id="proj-1",
        title="Chat",
        summary="- User: earlier question",
        created_at=timestamp,
        updated_at=timestamp,
    )
    project = Project(
        id="proj-1",
        organization_id="org-1",
        name="TrailMate",
        product_profile=ProductProfile(),
        created_at=timestamp,
        updated_at=timestamp,
    )
    messages = [_message("user" if index % 2 == 0 else "assistant", f"Message {index}", index) for index in range(12)]

    context = build_context(project, conversation, messages)

    assert context.summary == "- User: earlier question"
    assert context.project.id == "proj-1"
    assert [message.content for message in context.recent_messages] == [
        f"Message {index}" for index in range(4, 12)
    ]


# ---------------------------------------------------------------------------
# Chat routing and reply unit coverage
# ---------------------------------------------------------------------------


class _WrongValueStructuredProvider:
    def __init__(self) -> None:
        self.calls = 0

    async def generate_structured(self, system_prompt, user_content, output_model, *, max_attempts=None):
        self.calls += 1
        return ProviderResponse(status="available", provider="fake", value="not a classification")


class _RaisingStructuredProvider:
    async def generate_structured(self, system_prompt, user_content, output_model, *, max_attempts=None):
        raise RuntimeError("provider exploded with secret token")


class _EmptyValueChatProvider:
    async def generate_text(self, system_prompt, messages, *, max_tokens=None):
        return ProviderResponse(status="available", provider="fake", value="   ")


def _chat_context():
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    project = Project(
        id="proj-1",
        organization_id="org-1",
        name="TrailMate",
        product_profile=ProductProfile(target_customer="Weekend hikers", region="India"),
        created_at=timestamp,
        updated_at=timestamp,
    )
    conversation = Conversation(
        id="conv-1",
        project_id="proj-1",
        title="Chat",
        summary="- User: earlier note",
        created_at=timestamp,
        updated_at=timestamp,
    )
    return build_context(project, conversation, [])


@pytest.mark.asyncio
async def test_classify_intent_falls_back_when_llm_value_is_invalid_or_raises() -> None:
    wrong = _WrongValueStructuredProvider()
    intent, source = await classify_intent("Create a pricing agent", wrong)
    assert (intent, source) == (ConversationIntent.AGENT_CREATION, "rules")
    assert wrong.calls == 1

    intent, source = await classify_intent("Research the market in India", _RaisingStructuredProvider())
    assert (intent, source) == (ConversationIntent.NEW_RESEARCH_REQUEST, "rules")

    assert await classify_intent("Show my agents", None) == (ConversationIntent.AGENT_REGISTRY_QUERY, "rules")
    intent, source = await classify_intent("Hello", FakeStructuredProvider(ConversationIntent.AGENT_EXECUTION))
    assert (intent, source) == (ConversationIntent.AGENT_EXECUTION, "llm")


@pytest.mark.asyncio
async def test_unsupported_intents_get_honest_notices_without_calling_chat() -> None:
    chat = FakeChatProvider("Should never be called.")
    context = _chat_context()
    unsupported = [
        ConversationIntent.NEW_RESEARCH_REQUEST,
        ConversationIntent.DASHBOARD_MODIFICATION,
        ConversationIntent.AGENT_CREATION,
        ConversationIntent.AGENT_MODIFICATION,
        ConversationIntent.AGENT_EXECUTION,
        ConversationIntent.AGENT_REGISTRY_QUERY,
    ]

    for intent in unsupported:
        reply = await generate_reply(chat, intent=intent, message="Do the thing", context=context)
        assert reply.provider == "system"
        assert reply.content
        assert "available" in reply.content.lower()

    assert chat.calls == []


@pytest.mark.asyncio
async def test_offline_and_empty_model_replies_are_labelled_and_grounded() -> None:
    context = _chat_context()

    general = await generate_reply(None, intent=ConversationIntent.GENERAL_CONVERSATION, message="Hello", context=context)
    assert general.provider == "offline"
    assert "Offline mode" in general.content
    assert "saved in this conversation" in general.content

    info = await generate_reply(None, intent=ConversationIntent.INFORMATION_QUERY, message="What is saved?", context=context)
    assert info.provider == "offline"
    assert "Offline mode" in info.content
    assert "TrailMate" in info.content
    assert "Weekend hikers" in info.content
    assert "No research runs are linked to this project yet." in info.content

    empty = await generate_reply(
        _EmptyValueChatProvider(),
        intent=ConversationIntent.INFORMATION_QUERY,
        message="What is saved?",
        context=context,
    )
    assert empty.provider == "offline"
    assert "live model is unavailable" in empty.content
    assert "Weekend hikers" in empty.content

    failed_general = await generate_reply(
        FakeChatProvider(fail=True),
        intent=ConversationIntent.GENERAL_CONVERSATION,
        message="Hello",
        context=context,
    )
    assert failed_general.provider == "offline"
    assert "couldn't reach the live model" in failed_general.content

    failed_info = await generate_reply(
        FakeChatProvider(raise_error=True),
        intent=ConversationIntent.INFORMATION_QUERY,
        message="What is saved?",
        context=context,
    )
    assert failed_info.provider == "offline"
    assert "live model is unavailable" in failed_info.content
    assert "India" in failed_info.content
    assert "secret token" not in failed_info.content


# ---------------------------------------------------------------------------
# Service-level conversation and memory behaviour
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_project_with_empty_profile_fields_and_custom_conversation_titles() -> None:
    service = WorkspaceService(MemoryWorkspaceRepository())
    user = "user-1"

    project = await service.create_project(
        user,
        ProjectCreate.model_validate(
            {
                "name": "  Minimal project  ",
                "productProfile": {
                    "productName": " ",
                    "productDescription": "   ",
                    "targetCustomer": "",
                    "region": " ",
                    "additionalContext": "  ",
                },
            }
        ),
    )
    assert project.name == "Minimal project"
    assert project.product_profile.product_name is None
    assert project.product_profile.product_description == ""
    assert project.product_profile.target_customer == ""
    assert project.product_profile.region == ""
    assert project.product_profile.additional_context is None

    default = await service.create_conversation(project.id, user)
    custom = await service.create_conversation(
        project.id, user, ConversationCreate.model_validate({"title": "  Pricing research  "})
    )
    blank = await service.create_conversation(
        project.id, user, ConversationCreate.model_validate({"title": "   "})
    )
    assert default.title == "New conversation"
    assert custom.title == "Pricing research"
    assert blank.title == "New conversation"


@pytest.mark.asyncio
async def test_update_project_can_update_name_or_profile_independently() -> None:
    service = WorkspaceService(MemoryWorkspaceRepository())
    user = "user-1"
    project = await service.create_project(user, ProjectCreate.model_validate(project_payload()))

    renamed = await service.update_project(project.id, user, ProjectUpdate(name="Renamed project"))
    assert renamed.name == "Renamed project"
    assert renamed.product_profile.target_customer == "Independent retailers"
    assert renamed.product_profile.competitors == ["Store A", "Store B"]

    reprofiled = await service.update_project(
        project.id,
        user,
        ProjectUpdate(product_profile=ProductProfile(target_customer="Corner shops")),
    )
    assert reprofiled.name == "Renamed project"
    assert reprofiled.product_profile.target_customer == "Corner shops"
    assert reprofiled.product_profile.region == ""
    assert reprofiled.product_profile.price_range is None


@pytest.mark.asyncio
async def test_send_message_auto_titles_only_once_and_truncates_long_titles() -> None:
    service = WorkspaceService(MemoryWorkspaceRepository())
    user = "user-1"
    project = await service.create_project(user, ProjectCreate.model_validate({"name": "Project"}))
    conversation = await service.create_conversation(project.id, user)

    first = await service.send_message(
        project.id,
        conversation.id,
        user,
        ChatRequest.model_validate({"message": "   Hello   world\n again   "}),
    )
    assert first.conversation.title == "Hello world again"

    second = await service.send_message(
        project.id,
        conversation.id,
        user,
        ChatRequest.model_validate({"message": "A different follow-up question"}),
    )
    assert second.conversation.title == "Hello world again"

    other = await service.create_conversation(project.id, user)
    long = await service.send_message(
        project.id, other.id, user, ChatRequest.model_validate({"message": "x" * 200})
    )
    assert long.conversation.title == ("x" * 59) + "…"
    assert len(long.conversation.title) == 60


@pytest.mark.asyncio
async def test_long_conversation_sends_summary_plus_recent_window_only() -> None:
    repository = MemoryWorkspaceRepository()
    structured = FakeStructuredProvider(ConversationIntent.INFORMATION_QUERY)
    chat = FakeChatProvider("Model reply.")
    service = WorkspaceService(repository, llm_provider=structured, chat_provider=chat)
    user = "user-1"
    project = await service.create_project(user, ProjectCreate.model_validate(project_payload()))
    conversation = await service.create_conversation(project.id, user)

    response = None
    for number in range(1, 7):
        response = await service.send_message(
            project.id,
            conversation.id,
            user,
            ChatRequest.model_validate({"message": f"Question number {number}"}),
        )

    assert response is not None
    assert "Question number 1" in response.conversation.summary
    assert len(response.conversation.summary) <= 1200
    assert len(chat.calls) == 6

    last_call = chat.calls[-1]
    assert "CONVERSATION SUMMARY" in last_call["system"]
    assert "Question number 1" in last_call["system"]
    assert "Independent retailers" in last_call["system"]

    history = last_call["messages"]
    assert len(history) == 9
    assert history[0] == {"role": "user", "content": "Question number 2"}
    assert history[-1] == {"role": "user", "content": "Question number 6"}
    assert all("Question number 1" not in entry["content"] for entry in history)

    detail = await service.get_conversation_detail(project.id, conversation.id, user)
    assert len(detail.messages) == 12
    assert detail.messages[0].content == "Question number 1"
    assert detail.messages[-1].content == "Model reply."


# ---------------------------------------------------------------------------
# Repository guard and ordering coverage
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_memory_repository_orders_by_updated_and_guards_foreign_writes() -> None:
    repository = MemoryWorkspaceRepository()
    alice, bob = "mem-alice", "mem-bob"
    alice_org = await repository.ensure_personal_organization(alice)
    bob_org = await repository.ensure_personal_organization(bob)
    assert await repository.ensure_personal_organization(alice) == alice_org
    assert alice_org != bob_org

    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    older = Project(
        id="proj-old",
        organization_id=alice_org,
        name="Older",
        product_profile=ProductProfile(),
        created_at=t0,
        updated_at=t0,
    )
    newer = Project(
        id="proj-new",
        organization_id=alice_org,
        name="Newer",
        product_profile=ProductProfile(),
        created_at=t0,
        updated_at=t0 + timedelta(minutes=5),
    )
    await repository.create_project(older, alice)
    await repository.create_project(newer, alice)
    assert [project.id for project in await repository.list_projects(alice)] == ["proj-new", "proj-old"]
    assert await repository.list_projects(bob) == []

    with pytest.raises(PermissionError):
        await repository.create_project(
            newer.model_copy(update={"id": "proj-hijack", "organization_id": bob_org}), alice
        )
    assert await repository.update_project(older.model_copy(update={"name": "Hijacked"}), bob) is False
    assert (await repository.get_project("proj-old", alice)).name == "Older"

    moved = older.model_copy(update={"organization_id": bob_org, "updated_at": t0 + timedelta(minutes=10)})
    assert await repository.update_project(moved, alice) is True
    reloaded = await repository.get_project("proj-old", alice)
    assert reloaded.organization_id == alice_org
    assert await repository.get_project("proj-old", bob) is None

    conv_old = Conversation(
        id="conv-old", project_id="proj-old", title="Old", summary="", created_at=t0, updated_at=t0
    )
    conv_new = Conversation(
        id="conv-new",
        project_id="proj-old",
        title="New",
        summary="",
        created_at=t0,
        updated_at=t0 + timedelta(minutes=1),
    )
    assert await repository.create_conversation(conv_old, bob) is False
    assert await repository.create_conversation(
        conv_old.model_copy(update={"project_id": "proj-missing"}), alice
    ) is False
    assert await repository.create_conversation(conv_old, alice) is True
    assert await repository.create_conversation(conv_new, alice) is True
    assert [conversation.id for conversation in await repository.list_conversations("proj-old", alice)] == [
        "conv-new",
        "conv-old",
    ]
    assert await repository.list_conversations("proj-missing", alice) is None
    assert await repository.get_conversation("conv-old", bob) is None

    message = Message(id="msg-1", conversation_id="conv-old", role="user", content="Hi", created_at=t0)
    assert await repository.add_message(message, bob) is False
    assert await repository.add_message(message, alice) is True
    assert await repository.list_messages("conv-old", bob) is None
    assert [item.id for item in await repository.list_messages("conv-old", alice)] == ["msg-1"]
    assert await repository.list_messages("conv-missing", alice) is None


@pytest.mark.asyncio
async def test_sql_repository_enforces_membership_and_orders_results(tmp_path) -> None:
    repository = SqlWorkspaceRepository(f"sqlite:///{tmp_path}/guards.db")
    alice, bob = "sql-alice", "sql-bob"
    alice_org = await repository.ensure_personal_organization(alice)
    assert await repository.ensure_personal_organization(alice) == alice_org
    bob_org = await repository.ensure_personal_organization(bob)
    assert alice_org != bob_org

    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    older = Project(
        id="proj-old",
        organization_id=alice_org,
        name="Older",
        product_profile=ProductProfile(),
        created_at=t0,
        updated_at=t0,
    )
    newer = Project(
        id="proj-new",
        organization_id=alice_org,
        name="Newer",
        product_profile=ProductProfile(
            product_name="Newer product",
            product_description="Saved description.",
            target_customer="Shops",
            region="India",
            competitors=["A"],
            additional_context="Context",
        ),
        created_at=t0,
        updated_at=t0 + timedelta(hours=1),
    )
    await repository.create_project(older, alice)
    await repository.create_project(newer, alice)

    assert [project.id for project in await repository.list_projects(alice)] == ["proj-new", "proj-old"]
    assert await repository.list_projects(bob) == []
    empty_profile = await repository.get_project("proj-old", alice)
    assert empty_profile.product_profile.model_dump(by_alias=True) == {
        "productName": None,
        "productDescription": "",
        "targetCustomer": "",
        "region": "",
        "priceRange": None,
        "competitors": [],
        "additionalContext": None,
    }
    loaded_newer = await repository.get_project("proj-new", alice)
    assert loaded_newer.product_profile.product_name == "Newer product"
    assert loaded_newer.product_profile.competitors == ["A"]

    with pytest.raises(PermissionError):
        await repository.create_project(
            newer.model_copy(update={"id": "proj-hijack", "organization_id": bob_org}), alice
        )
    assert await repository.update_project(older.model_copy(update={"name": "Hijacked"}), bob) is False
    assert (await repository.get_project("proj-old", alice)).name == "Older"
    assert await repository.get_project("proj-old", bob) is None

    await repository.update_project(
        older.model_copy(update={"name": "Renamed", "updated_at": t0 + timedelta(hours=2)}), alice
    )
    assert [project.id for project in await repository.list_projects(alice)] == ["proj-old", "proj-new"]

    conv_old = Conversation(
        id="conv-old", project_id="proj-old", title="Old", summary="", created_at=t0, updated_at=t0
    )
    conv_new = Conversation(
        id="conv-new",
        project_id="proj-old",
        title="New",
        summary="",
        created_at=t0,
        updated_at=t0 + timedelta(minutes=1),
    )
    assert await repository.create_conversation(conv_old, bob) is False
    assert await repository.create_conversation(
        conv_old.model_copy(update={"project_id": "proj-missing"}), alice
    ) is False
    assert await repository.create_conversation(conv_old, alice) is True
    assert await repository.create_conversation(conv_new, alice) is True
    assert [item.id for item in await repository.list_conversations("proj-old", alice)] == [
        "conv-new",
        "conv-old",
    ]
    assert await repository.list_conversations("proj-missing", alice) is None
    assert await repository.get_conversation("conv-old", bob) is None

    message = Message(id="msg-1", conversation_id="conv-old", role="user", content="Hi", created_at=t0)
    assert await repository.add_message(message, bob) is False
    assert await repository.add_message(message, alice) is True
    assert await repository.list_messages("conv-old", bob) is None
    assert await repository.list_messages("conv-missing", alice) is None
    assert [item.id for item in await repository.list_messages("conv-old", alice)] == ["msg-1"]

    await repository.update_conversation(
        conv_old.model_copy(update={"title": "Renamed", "summary": "Sum", "updated_at": t0 + timedelta(hours=3)})
    )
    reloaded = await repository.get_conversation("conv-old", alice)
    assert (reloaded.title, reloaded.summary) == ("Renamed", "Sum")
    assert [item.id for item in await repository.list_conversations("proj-old", alice)] == [
        "conv-old",
        "conv-new",
    ]
