"""Contracts for sandboxed user-agent executions and their persisted history."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import Field

from app.agent_builder.schemas import AgentMemoryScope
from app.research.schemas import AgentPermission, TaskBudget
from app.schemas import (
    ApiModel,
    AssessmentArtifact,
    Claim,
    CompetitorObservation,
    CustomerVoiceTheme,
    EvidenceRecord,
    ReportArtifact,
    SourceSnapshot,
)


class AgentExecutionStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"


TERMINAL_EXECUTION_STATUSES = frozenset({
    AgentExecutionStatus.COMPLETED,
    AgentExecutionStatus.PARTIAL,
    AgentExecutionStatus.FAILED,
    AgentExecutionStatus.CANCELLED,
})


class AgentExecutionCreate(ApiModel):
    objective: str | None = Field(default=None, max_length=1000)
    input_run_id: str | None = Field(default=None, max_length=120)
    budget: TaskBudget | None = None

    @property
    def clean_objective(self) -> str | None:
        if self.objective is None:
            return None
        cleaned = " ".join(self.objective.split())
        return cleaned or None


class ToolAuditRecord(ApiModel):
    calls: dict[str, int] = Field(default_factory=dict)
    denied: list[str] = Field(default_factory=list)


class AgentExecutionInput(ApiModel):
    objective: str | None = None
    input_run_id: str | None = None
    memory_scope: AgentMemoryScope
    permissions: list[AgentPermission]
    budget: TaskBudget
    tool_audit: ToolAuditRecord = Field(default_factory=ToolAuditRecord)


class AgentExecutionResult(ApiModel):
    sources: list[SourceSnapshot] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    observations: list[CompetitorObservation] = Field(default_factory=list)
    themes: list[CustomerVoiceTheme] = Field(default_factory=list)
    assessment: AssessmentArtifact | None = None
    report: ReportArtifact | None = None
    warnings: list[str] = Field(default_factory=list)
    tool_audit: ToolAuditRecord = Field(default_factory=ToolAuditRecord)


class AgentExecutionEvent(ApiModel):
    id: str
    execution_id: str
    type: str
    timestamp: datetime
    message: str
    status: str
    actor: str = "system"


class AgentExecutionSummary(ApiModel):
    id: str
    project_id: str
    agent_key: str
    agent_version_number: int = Field(ge=1)
    template: str
    status: AgentExecutionStatus
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    warning: str | None = None
    input: AgentExecutionInput
    events: list[AgentExecutionEvent] = Field(default_factory=list)


class AgentExecutionDetail(AgentExecutionSummary):
    result: AgentExecutionResult | None = None


__all__ = [
    "AgentExecutionCreate",
    "AgentExecutionDetail",
    "AgentExecutionEvent",
    "AgentExecutionInput",
    "AgentExecutionResult",
    "AgentExecutionStatus",
    "AgentExecutionSummary",
    "TERMINAL_EXECUTION_STATUSES",
    "ToolAuditRecord",
]
