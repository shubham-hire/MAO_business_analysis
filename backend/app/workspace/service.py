"""Tenant-scoped workspace services: projects, conversations and chat turns.

Every method takes the authenticated user id and checks organization
membership through the repository, so project data is isolated per user.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from app.research.schemas import ResearchDraftCreate, ResearchRunSummary
from app.workspace.chat import ReplyResult, classify_intent, generate_reply
from app.workspace.context import build_context, build_rolling_summary
from app.workspace.repository import WorkspaceRepository
from app.workspace.schemas import (
    ChatRequest,
    ChatResponse,
    Conversation,
    ConversationCreate,
    ConversationDetail,
    ConversationIntent,
    Message,
    ProductProfile,
    Project,
    ProjectCreate,
    ProjectUpdate,
)


class ProjectNotFound(Exception):
    """The project does not exist or the user cannot access it."""


class ConversationNotFound(Exception):
    """The conversation does not exist in an accessible project."""


_logger = logging.getLogger(__name__)
DEFAULT_CONVERSATION_TITLE = "New conversation"
_TITLE_LIMIT = 60


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _derive_title(message: str) -> str:
    collapsed = " ".join(message.split())
    if len(collapsed) <= _TITLE_LIMIT:
        return collapsed
    return collapsed[: _TITLE_LIMIT - 1].rstrip() + "…"


class WorkspaceService:
    def __init__(
        self,
        repository: WorkspaceRepository,
        *,
        llm_provider: object | None = None,
        chat_provider: object | None = None,
        research_service: object | None = None,
        dashboard_service: object | None = None,
        agent_service: object | None = None,
        agent_execution_manager: object | None = None,
        dispatcher: object | None = None,
    ) -> None:
        self.repository = repository
        self.llm_provider = llm_provider
        self.chat_provider = chat_provider
        self.research_service = research_service
        self.dashboard_service = dashboard_service
        self.agent_service = agent_service
        self.agent_execution_manager = agent_execution_manager
        self.dispatcher = dispatcher

    # --- Projects -----------------------------------------------------------

    async def list_projects(self, user_id: str) -> list[Project]:
        return await self.repository.list_projects(user_id)

    async def create_project(self, user_id: str, payload: ProjectCreate) -> Project:
        organization_id = await self.repository.ensure_personal_organization(user_id)
        timestamp = _now()
        project = Project(
            id=_new_id("proj"),
            organization_id=organization_id,
            name=payload.name,
            product_profile=payload.product_profile or ProductProfile(),
            created_at=timestamp,
            updated_at=timestamp,
        )
        await self.repository.create_project(project, user_id)
        return project

    async def get_project(self, project_id: str, user_id: str) -> Project:
        project = await self.repository.get_project(project_id, user_id)
        if project is None:
            raise ProjectNotFound(project_id)
        return project

    async def update_project(self, project_id: str, user_id: str, payload: ProjectUpdate) -> Project:
        existing = await self.get_project(project_id, user_id)
        updates: dict[str, object] = {"updated_at": _now()}
        if payload.name is not None:
            updates["name"] = payload.name
        if payload.product_profile is not None:
            updates["product_profile"] = payload.product_profile
        updated = existing.model_copy(update=updates)
        if not await self.repository.update_project(updated, user_id):
            raise ProjectNotFound(project_id)
        return updated

    # --- Conversations ------------------------------------------------------

    async def list_conversations(self, project_id: str, user_id: str) -> list[Conversation]:
        conversations = await self.repository.list_conversations(project_id, user_id)
        if conversations is None:
            raise ProjectNotFound(project_id)
        return conversations

    async def create_conversation(
        self, project_id: str, user_id: str, payload: ConversationCreate | None = None
    ) -> Conversation:
        timestamp = _now()
        conversation = Conversation(
            id=_new_id("conv"),
            project_id=project_id,
            title=(payload.title if payload and payload.title else DEFAULT_CONVERSATION_TITLE),
            summary="",
            created_at=timestamp,
            updated_at=timestamp,
        )
        if not await self.repository.create_conversation(conversation, user_id):
            raise ProjectNotFound(project_id)
        return conversation

    async def get_conversation_detail(
        self, project_id: str, conversation_id: str, user_id: str
    ) -> ConversationDetail:
        conversation = await self._require_conversation(project_id, conversation_id, user_id)
        messages = await self.repository.list_messages(conversation_id, user_id)
        if messages is None:
            raise ConversationNotFound(conversation_id)
        return ConversationDetail(conversation=conversation, messages=messages)

    async def send_message(
        self,
        project_id: str,
        conversation_id: str,
        user_id: str,
        payload: ChatRequest,
        *,
        background_tasks: object | None = None,
    ) -> ChatResponse:
        project = await self.get_project(project_id, user_id)
        conversation = await self._require_conversation(project_id, conversation_id, user_id)
        prior_messages = await self.repository.list_messages(conversation_id, user_id)
        if prior_messages is None:
            raise ConversationNotFound(conversation_id)

        research_memory: str | None = None
        if self.research_service is not None:
            try:
                research_memory = await self.research_service.research_memory(project_id, user_id)
            except Exception as error:  # research memory must never block chat persistence
                _logger.warning("Research memory unavailable (%s); using project memory only.", type(error).__name__)
        context = build_context(
            project, conversation, prior_messages, research_memory=research_memory
        )
        intent, _source = await classify_intent(payload.message, self.llm_provider)

        user_message = Message(
            id=_new_id("msg"),
            conversation_id=conversation_id,
            role="user",
            content=payload.message,
            intent=intent,
            provider=None,
            created_at=_now(),
        )
        if not await self.repository.add_message(user_message, user_id):
            raise ConversationNotFound(conversation_id)

        research_run: ResearchRunSummary | None = None
        dashboard_change = None
        agent_summary = None
        agent_execution = None
        m3_intents = {
            ConversationIntent.DASHBOARD_MODIFICATION,
            ConversationIntent.AGENT_CREATION,
            ConversationIntent.AGENT_MODIFICATION,
            ConversationIntent.AGENT_EXECUTION,
            ConversationIntent.AGENT_REGISTRY_QUERY,
        }
        if intent == ConversationIntent.NEW_RESEARCH_REQUEST and self.research_service is not None:
            from app.research.service import ResearchProfileIncomplete

            try:
                research_run = await self.research_service.create_draft(
                    project_id,
                    user_id,
                    ResearchDraftCreate(
                        objective=payload.message[:2000], conversation_id=conversation_id
                    ),
                    origin="chat",
                )
                task_count = len(research_run.research_plan.tasks) if research_run.research_plan else 0
                reply = ReplyResult(
                    content=(
                        f"I saved your research request and created a draft run ({research_run.id}) "
                        f"with a {task_count}-task, dependency-aware research plan. It is awaiting "
                        "your confirmation of the proposed market definition in the Research panel "
                        "before any external research starts."
                    ),
                    provider="system",
                )
            except ResearchProfileIncomplete as error:
                reply = ReplyResult(
                    content=(
                        "I saved your research request, but I can't create a research draft yet "
                        "because the product profile is missing: " + ", ".join(error.missing_fields) + ". "
                        "Add those details in the project overview, then send your request again."
                    ),
                    provider="system",
                )
        elif intent in m3_intents and (
            self.dashboard_service is not None
            or self.agent_service is not None
            or self.agent_execution_manager is not None
        ):
            from app.workspace.actions import ActionServices, handle_m3_intent

            action = await handle_m3_intent(
                intent,
                payload.message,
                project_id,
                user_id,
                ActionServices(
                    dashboard_service=self.dashboard_service,
                    agent_service=self.agent_service,
                    agent_execution_manager=self.agent_execution_manager,
                    background_tasks=background_tasks,
                    dispatcher=self.dispatcher,
                ),
                self.llm_provider,
            )
            reply = action.reply
            dashboard_change = action.dashboard
            agent_summary = action.agent
            agent_execution = action.agent_execution
        else:
            reply = await generate_reply(
                self.chat_provider,
                intent=intent,
                message=payload.message,
                context=context,
            )
        assistant_message = Message(
            id=_new_id("msg"),
            conversation_id=conversation_id,
            role="assistant",
            content=reply.content,
            intent=intent,
            provider=reply.provider,
            created_at=_now(),
        )
        if not await self.repository.add_message(assistant_message, user_id):
            raise ConversationNotFound(conversation_id)

        title = conversation.title
        if title == DEFAULT_CONVERSATION_TITLE and not prior_messages:
            title = _derive_title(payload.message)
        summary = build_rolling_summary([*prior_messages, user_message, assistant_message])
        updated_conversation = conversation.model_copy(
            update={
                "title": title,
                "summary": summary,
                "updated_at": assistant_message.created_at,
            }
        )
        await self.repository.update_conversation(updated_conversation)
        return ChatResponse(
            conversation=updated_conversation,
            user_message=user_message,
            assistant_message=assistant_message,
            intent=intent,
            research_run=research_run,
            dashboard=dashboard_change,
            agent=agent_summary,
            agent_execution=agent_execution,
        )

    async def _require_conversation(
        self, project_id: str, conversation_id: str, user_id: str
    ) -> Conversation:
        conversation = await self.repository.get_conversation(conversation_id, user_id)
        if conversation is None or conversation.project_id != project_id:
            raise ConversationNotFound(conversation_id)
        return conversation
