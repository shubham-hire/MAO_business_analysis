"""Validated contracts for research plans, agent registry entries and task state.

All models use snake_case field names in Python with camelCase JSON aliases via
`ApiModel`, and forbid unknown fields so unvalidated model output can never be
persisted into research state.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from app.schemas import ApiModel, RunDetail, RunSummary


class ResearchTaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


TERMINAL_TASK_STATUSES = frozenset({
    ResearchTaskStatus.COMPLETED,
    ResearchTaskStatus.PARTIAL,
    ResearchTaskStatus.FAILED,
    ResearchTaskStatus.SKIPPED,
    ResearchTaskStatus.CANCELLED,
})


class AgentKind(StrEnum):
    BUILT_IN = "built_in"
    TEMPORARY = "temporary"
    USER = "user"


class AgentTemplate(StrEnum):
    MARKET_RESEARCH = "market_research"
    COMPETITOR_RESEARCH = "competitor_research"
    CUSTOMER_VOICE = "customer_voice"
    CLAIM_EXTRACTION = "claim_extraction"
    EVIDENCE_VERIFICATION = "evidence_verification"
    FEASIBILITY_ASSESSMENT = "feasibility_assessment"
    REPORT_GENERATION = "report_generation"


class AgentPermission(StrEnum):
    SEARCH_SOURCES = "search_sources"
    CALL_LLM = "call_llm"
    READ_SOURCES = "read_sources"
    READ_CLAIMS = "read_claims"
    WRITE_ARTIFACTS = "write_artifacts"


TEMPLATE_STAGE: dict[AgentTemplate, str] = {
    AgentTemplate.MARKET_RESEARCH: "market_statistics",
    AgentTemplate.COMPETITOR_RESEARCH: "competitor_research",
    AgentTemplate.CUSTOMER_VOICE: "customer_voice",
    AgentTemplate.CLAIM_EXTRACTION: "claim_extraction",
    AgentTemplate.EVIDENCE_VERIFICATION: "evidence_verification",
    AgentTemplate.FEASIBILITY_ASSESSMENT: "assessment",
    AgentTemplate.REPORT_GENERATION: "report_generation",
}

REQUIRED_PLAN_TEMPLATES: tuple[AgentTemplate, ...] = tuple(AgentTemplate)

# Templates that must have completed predecessors in a valid plan.
PREREQUISITE_TEMPLATES: dict[AgentTemplate, tuple[AgentTemplate, ...]] = {
    AgentTemplate.CLAIM_EXTRACTION: (
        AgentTemplate.MARKET_RESEARCH,
        AgentTemplate.COMPETITOR_RESEARCH,
        AgentTemplate.CUSTOMER_VOICE,
    ),
    AgentTemplate.EVIDENCE_VERIFICATION: (AgentTemplate.CLAIM_EXTRACTION,),
    AgentTemplate.FEASIBILITY_ASSESSMENT: (AgentTemplate.EVIDENCE_VERIFICATION,),
    AgentTemplate.REPORT_GENERATION: (AgentTemplate.FEASIBILITY_ASSESSMENT,),
}


class TaskBudget(ApiModel):
    max_iterations: int = Field(ge=1, le=5)
    max_queries: int = Field(ge=0, le=20)
    max_model_calls: int = Field(ge=0, le=10)
    max_sources: int = Field(ge=0, le=50)
    timeout_seconds: float = Field(gt=0, le=300)


class AgentDefinition(ApiModel):
    key: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_]{1,63}$")
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=1000)
    kind: AgentKind = AgentKind.BUILT_IN
    template: AgentTemplate
    allowed_templates: list[AgentTemplate] = Field(min_length=1, max_length=len(AgentTemplate))
    capabilities: list[str] = Field(min_length=1, max_length=20)
    permissions: list[AgentPermission] = Field(min_length=1, max_length=len(AgentPermission))
    input_fields: list[str] = Field(default_factory=list, max_length=20)
    output_fields: list[str] = Field(default_factory=list, max_length=20)
    default_budget: TaskBudget
    max_budget: TaskBudget
    max_task_retries: int = Field(default=1, ge=0, le=2)
    memory_scope: Literal["task", "project"] = "task"
    version: str = Field(default="1.0.0", min_length=1, max_length=40)
    enabled: bool = True

    @field_validator("name", "description", "version", mode="before")
    @classmethod
    def _trim_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("capabilities", "permissions", "allowed_templates", mode="before")
    @classmethod
    def _unique_entries(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        unique: list[Any] = []
        seen: set[Any] = set()
        for item in value:
            key = item.strip() if isinstance(item, str) else item
            if key in ("", None) or key in seen:
                continue
            unique.append(key)
            seen.add(key)
        return unique

    @model_validator(mode="after")
    def _validate_shape(self) -> "AgentDefinition":
        if self.template not in self.allowed_templates:
            raise ValueError("allowed_templates must include the primary template")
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


class ResearchTaskSpec(ApiModel):
    id: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_-]{1,63}$")
    title: str = Field(min_length=1, max_length=200)
    objective: str = Field(min_length=1, max_length=1000)
    agent_key: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_]{1,63}$")
    template: AgentTemplate
    depends_on: list[str] = Field(default_factory=list, max_length=12)
    focus: list[str] = Field(default_factory=list, max_length=12)
    budget: TaskBudget | None = None
    max_retries: int = Field(default=0, ge=0, le=2)

    @field_validator("title", "objective", mode="before")
    @classmethod
    def _trim_required(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("depends_on", "focus", mode="before")
    @classmethod
    def _normalize_lists(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = [value]
        if value is None:
            return []
        if not isinstance(value, list):
            return value
        normalized: list[str] = []
        seen: set[str] = set()
        for item in value:
            if not isinstance(item, str):
                continue
            clean = " ".join(item.split())
            if len(clean) > 120:
                clean = clean[:120].strip()
            if clean and clean not in seen:
                normalized.append(clean)
                seen.add(clean)
        return normalized


class ResearchPlan(ApiModel):
    objective: str = Field(min_length=3, max_length=2000)
    rationale: str = Field(default="", max_length=1000)
    tasks: list[ResearchTaskSpec] = Field(min_length=1, max_length=12)
    planner: Literal["deterministic", "llm"] = "deterministic"
    warnings: list[str] = Field(default_factory=list, max_length=20)
    created_at: datetime | None = None

    @field_validator("objective", "rationale", mode="before")
    @classmethod
    def _trim_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def _validate_graph(self) -> "ResearchPlan":
        ids = [task.id for task in self.tasks]
        if len(ids) != len(set(ids)):
            raise ValueError("task ids must be unique")
        known = set(ids)
        for task in self.tasks:
            if task.id in task.depends_on:
                raise ValueError(f"task {task.id} cannot depend on itself")
            for dependency in task.depends_on:
                if dependency not in known:
                    raise ValueError(f"task {task.id} depends on unknown task {dependency}")
        # Kahn's algorithm rejects dependency cycles before any task can be scheduled.
        indegree = {task.id: len(task.depends_on) for task in self.tasks}
        children: dict[str, list[str]] = {task.id: [] for task in self.tasks}
        for task in self.tasks:
            for dependency in task.depends_on:
                children[dependency].append(task.id)
        queue = [task_id for task_id, degree in indegree.items() if degree == 0]
        visited = 0
        while queue:
            current = queue.pop()
            visited += 1
            for child in children[current]:
                indegree[child] -= 1
                if indegree[child] == 0:
                    queue.append(child)
        if visited != len(self.tasks):
            raise ValueError("research plan contains a dependency cycle")
        return self


class ResearchPlanDraft(ApiModel):
    """Strict structured output accepted from an optional LLM planner."""

    objective: str = Field(min_length=3, max_length=2000)
    rationale: str = Field(default="", max_length=1000)
    tasks: list[ResearchTaskSpec] = Field(min_length=1, max_length=12)

    @field_validator("objective", "rationale", mode="before")
    @classmethod
    def _trim_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class ResearchTaskState(ApiModel):
    task_id: str
    agent_key: str
    template: AgentTemplate
    status: ResearchTaskStatus = ResearchTaskStatus.PENDING
    attempts: int = Field(default=0, ge=0, le=10)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    warning: str | None = Field(default=None, max_length=1000)
    error_code: str | None = Field(default=None, max_length=120)
    source_count: int = Field(default=0, ge=0)
    claim_count: int = Field(default=0, ge=0)
    evidence_count: int = Field(default=0, ge=0)
    query_count: int = Field(default=0, ge=0)
    model_call_count: int = Field(default=0, ge=0)
    budget_exhausted: bool = False


class ResearchRequest(ApiModel):
    objective: str = Field(min_length=3, max_length=2000)
    origin: Literal["chat", "workspace"] = "workspace"

    @field_validator("objective", mode="before")
    @classmethod
    def _trim_objective(cls, value: Any) -> Any:
        return " ".join(value.split()) if isinstance(value, str) else value


class ResearchDraftCreate(ApiModel):
    objective: str | None = Field(default=None, max_length=2000)
    conversation_id: str | None = Field(default=None, min_length=1, max_length=120)

    @field_validator("objective", mode="before")
    @classmethod
    def _trim_objective(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = " ".join(value.split())
            return cleaned or None
        return value

    @field_validator("conversation_id", mode="before")
    @classmethod
    def _trim_conversation(cls, value: Any) -> Any:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value


class ResearchRunSummary(RunSummary):
    """Run summary extended with optional project-linked research state."""

    project_id: str | None = None
    conversation_id: str | None = None
    research_request: ResearchRequest | None = None
    research_plan: ResearchPlan | None = None
    research_tasks: list[ResearchTaskState] = Field(default_factory=list)


class ResearchRunDetail(RunDetail):
    """Run detail extended with optional project-linked research state."""

    project_id: str | None = None
    conversation_id: str | None = None
    research_request: ResearchRequest | None = None
    research_plan: ResearchPlan | None = None
    research_tasks: list[ResearchTaskState] = Field(default_factory=list)


__all__ = [
    "AgentDefinition",
    "AgentKind",
    "AgentPermission",
    "AgentTemplate",
    "PREREQUISITE_TEMPLATES",
    "REQUIRED_PLAN_TEMPLATES",
    "ResearchDraftCreate",
    "ResearchPlan",
    "ResearchPlanDraft",
    "ResearchRequest",
    "ResearchRunDetail",
    "ResearchRunSummary",
    "ResearchTaskSpec",
    "ResearchTaskState",
    "ResearchTaskStatus",
    "TEMPLATE_STAGE",
    "TERMINAL_TASK_STATUSES",
    "TaskBudget",
]
