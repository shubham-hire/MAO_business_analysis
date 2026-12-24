from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import Field, field_validator

from app.agent_builder.execution_schemas import AgentExecutionSummary
from app.agent_builder.schemas import UserAgentSummary
from app.research.schemas import ResearchRunSummary
from app.schemas import ApiModel, PriceRange


class ConversationIntent(StrEnum):
    INFORMATION_QUERY = "information_query"
    NEW_RESEARCH_REQUEST = "new_research_request"
    DASHBOARD_MODIFICATION = "dashboard_modification"
    AGENT_CREATION = "agent_creation"
    AGENT_MODIFICATION = "agent_modification"
    AGENT_EXECUTION = "agent_execution"
    AGENT_REGISTRY_QUERY = "agent_registry_query"
    GENERAL_CONVERSATION = "general_conversation"


class ProductProfile(ApiModel):
    product_name: str | None = Field(default=None, max_length=160)
    product_description: str = Field(default="", max_length=5000)
    target_customer: str = Field(default="", max_length=500)
    region: str = Field(default="", max_length=160)
    price_range: PriceRange | None = None
    competitors: list[str] = Field(default_factory=list, max_length=20)
    additional_context: str | None = Field(default=None, max_length=3000)

    @field_validator("product_description", "target_customer", "region")
    @classmethod
    def _trim_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("product_name", "additional_context")
    @classmethod
    def _trim_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed or None

    @field_validator("competitors")
    @classmethod
    def _normalize_competitors(cls, value: list[str]) -> list[str]:
        unique: list[str] = []
        seen: set[str] = set()
        for name in value:
            trimmed = name.strip()
            key = trimmed.casefold()
            if trimmed and key not in seen:
                seen.add(key)
                unique.append(trimmed)
        return unique


class ProjectCreate(ApiModel):
    name: str = Field(min_length=1, max_length=160)
    product_profile: ProductProfile | None = None

    @field_validator("name")
    @classmethod
    def _trim_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Project name is required.")
        return trimmed


class ProjectUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    product_profile: ProductProfile | None = None

    @field_validator("name")
    @classmethod
    def _trim_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Project name is required.")
        return trimmed


class Project(ApiModel):
    id: str
    organization_id: str
    name: str
    product_profile: ProductProfile
    created_at: datetime
    updated_at: datetime


class ConversationCreate(ApiModel):
    title: str | None = Field(default=None, max_length=200)

    @field_validator("title")
    @classmethod
    def _trim_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed or None


class Conversation(ApiModel):
    id: str
    project_id: str
    title: str
    summary: str = ""
    created_at: datetime
    updated_at: datetime


MessageRole = Literal["user", "assistant", "system"]


class Message(ApiModel):
    id: str
    conversation_id: str
    role: MessageRole
    content: str
    intent: ConversationIntent | None = None
    provider: str | None = None
    created_at: datetime


class ConversationDetail(ApiModel):
    conversation: Conversation
    messages: list[Message]


class ChatRequest(ApiModel):
    message: str = Field(min_length=1, max_length=4000)

    @field_validator("message")
    @classmethod
    def _trim_message(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Message is required.")
        return trimmed


class DashboardChange(ApiModel):
    dashboard_id: str
    version_number: int = Field(ge=1)
    action: Literal["created", "edited", "restored", "unchanged"]


class ChatResponse(ApiModel):
    conversation: Conversation
    user_message: Message
    assistant_message: Message
    intent: ConversationIntent
    research_run: ResearchRunSummary | None = None
    dashboard: DashboardChange | None = None
    agent: UserAgentSummary | None = None
    agent_execution: AgentExecutionSummary | None = None


class IntentClassification(ApiModel):
    intent: ConversationIntent
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str = Field(default="", max_length=300)


class ProjectList(ApiModel):
    projects: list[Project]
