"""Strict structured proposals for conversational dashboard and agent edits."""

from __future__ import annotations

from pydantic import Field

from app.agent_builder.schemas import UserAgentConfig
from app.schemas import ApiModel


class AgentDraftProposal(ApiModel):
    config: UserAgentConfig
    change_summary: str = Field(default="Created from chat.", max_length=300)


class AgentEditProposal(ApiModel):
    config: UserAgentConfig
    base_version_number: int | None = Field(default=None, ge=1)
    change_summary: str = Field(default="", max_length=300)


__all__ = ["AgentDraftProposal", "AgentEditProposal"]
