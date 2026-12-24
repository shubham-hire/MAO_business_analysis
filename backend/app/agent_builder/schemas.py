"""Strict contracts for persistent user agents and immutable config versions.

User agents are declarative configurations of one of the vetted research
templates. They cannot declare executable code, arbitrary tools, credentials or
output schemas; permissions and budgets are bounded by the built-in registry.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field, field_validator, model_validator

from app.research.schemas import AgentPermission, AgentTemplate, TaskBudget
from app.schemas import ApiModel


class AgentMemoryScope(StrEnum):
    TASK = "task"
    PROJECT = "project"


class UserAgentConfig(ApiModel):
    key: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_]{1,63}$")
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=1000)
    template: AgentTemplate
    capabilities: list[str] = Field(min_length=1, max_length=12)
    focus_terms: list[str] = Field(default_factory=list, max_length=8)
    permissions: list[AgentPermission] = Field(min_length=1, max_length=len(AgentPermission))
    default_budget: TaskBudget
    max_budget: TaskBudget
    max_retries: int = Field(default=0, ge=0, le=2)
    memory_scope: AgentMemoryScope = AgentMemoryScope.TASK
    enabled: bool = True

    @field_validator("name", "description", mode="before")
    @classmethod
    def _trim_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("capabilities", mode="before")
    @classmethod
    def _normalize_capabilities(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        normalized: list[str] = []
        for item in value:
            if not isinstance(item, str):
                raise ValueError("capabilities must be strings")
            clean = "_".join(item.strip().lower().split())
            if clean and clean not in normalized:
                normalized.append(clean)
        return normalized

    @field_validator("focus_terms", mode="before")
    @classmethod
    def _normalize_focus(cls, value: Any) -> Any:
        if value is None:
            return []
        if not isinstance(value, list):
            return value
        normalized: list[str] = []
        for item in value:
            if not isinstance(item, str):
                raise ValueError("focusTerms must be strings")
            clean = " ".join(item.split())[:60]
            if clean and clean not in normalized:
                normalized.append(clean)
        return normalized

    @field_validator("permissions", mode="before")
    @classmethod
    def _unique_permissions(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        seen: list[Any] = []
        for item in value:
            if item not in seen:
                seen.append(item)
        return seen

    @model_validator(mode="after")
    def _validate_shape(self) -> "UserAgentConfig":
        for capability in self.capabilities:
            if not capability.replace("_", "").isalnum() or not capability[0].isalpha():
                raise ValueError(f"invalid capability tag: {capability}")
        for field_name in (
            "max_iterations",
            "max_queries",
            "max_model_calls",
            "max_sources",
            "timeout_seconds",
        ):
            if getattr(self.default_budget, field_name) > getattr(self.max_budget, field_name):
                raise ValueError("default_budget cannot exceed max_budget")
        return self


class UserAgentCreate(UserAgentConfig):
    change_summary: str = Field(default="Initial version.", max_length=300)


class UserAgentVersionCreate(ApiModel):
    config: UserAgentConfig
    base_version_number: int | None = Field(default=None, ge=1)
    change_summary: str = Field(default="", max_length=300)


class UserAgentRollbackRequest(ApiModel):
    version_number: int = Field(ge=1)
    change_summary: str = Field(default="", max_length=300)


class UserAgentVersionSummary(ApiModel):
    version_number: int = Field(ge=1)
    summary: str
    created_at: datetime
    created_by: str
    restored_from_version_number: int | None = None


class UserAgentVersion(ApiModel):
    version_number: int = Field(ge=1)
    summary: str
    created_at: datetime
    created_by: str
    restored_from_version_number: int | None = None
    config: UserAgentConfig


class UserAgentSummary(ApiModel):
    key: str
    name: str
    description: str
    template: AgentTemplate
    capabilities: list[str]
    focus_terms: list[str]
    permissions: list[AgentPermission]
    default_budget: TaskBudget
    max_budget: TaskBudget
    max_retries: int
    memory_scope: AgentMemoryScope
    enabled: bool
    input_fields: list[str]
    output_fields: list[str]
    current_version_number: int = Field(ge=1)
    version_count: int = Field(ge=1)
    created_at: datetime
    updated_at: datetime


class UserAgentDetail(UserAgentSummary):
    current_version: UserAgentVersion
    versions: list[UserAgentVersionSummary] = Field(default_factory=list)


__all__ = [
    "AgentMemoryScope",
    "UserAgentConfig",
    "UserAgentCreate",
    "UserAgentDetail",
    "UserAgentRollbackRequest",
    "UserAgentSummary",
    "UserAgentVersion",
    "UserAgentVersionCreate",
    "UserAgentVersionSummary",
]
