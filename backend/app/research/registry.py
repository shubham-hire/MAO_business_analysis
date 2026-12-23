"""Built-in agent registry and strict task validation.

The registry is the single place that declares what each built-in agent is
allowed to do. Plans proposed by a model are checked against these definitions
before anything is executed; a task can never exceed its agent's permissions,
allowed templates, retry limit or budget caps.
"""

from __future__ import annotations

from app.agents.contracts import AgentBudget
from app.research.schemas import (
    PREREQUISITE_TEMPLATES,
    REQUIRED_PLAN_TEMPLATES,
    AgentDefinition,
    AgentPermission,
    AgentTemplate,
    ResearchPlan,
    ResearchTaskSpec,
    TaskBudget,
)


class ResearchValidationError(ValueError):
    """A research plan or task violates registry policy."""


class UnknownAgentError(ResearchValidationError):
    pass


class PlanValidationError(ResearchValidationError):
    pass


_SEARCH_PERMISSIONS = [
    AgentPermission.SEARCH_SOURCES,
    AgentPermission.CALL_LLM,
    AgentPermission.READ_CLAIMS,
    AgentPermission.WRITE_ARTIFACTS,
]
_ANALYSIS_PERMISSIONS = [
    AgentPermission.READ_SOURCES,
    AgentPermission.READ_CLAIMS,
    AgentPermission.CALL_LLM,
    AgentPermission.WRITE_ARTIFACTS,
]
_DETERMINISTIC_PERMISSIONS = [
    AgentPermission.READ_SOURCES,
    AgentPermission.READ_CLAIMS,
    AgentPermission.WRITE_ARTIFACTS,
]


def _budget(
    *,
    max_iterations: int = 1,
    max_queries: int = 0,
    max_model_calls: int = 0,
    max_sources: int = 30,
    timeout_seconds: float = 120.0,
) -> TaskBudget:
    return TaskBudget(
        max_iterations=max_iterations,
        max_queries=max_queries,
        max_model_calls=max_model_calls,
        max_sources=max_sources,
        timeout_seconds=timeout_seconds,
    )


def _cap() -> TaskBudget:
    """Built-in agent ceilings, stricter than the schema's absolute maxima."""
    return TaskBudget(
        max_iterations=3,
        max_queries=12,
        max_model_calls=8,
        max_sources=30,
        timeout_seconds=240.0,
    )


BUILT_IN_AGENTS: tuple[AgentDefinition, ...] = (
    AgentDefinition(
        key="market_specialist",
        name="Market Statistics Specialist",
        description="Collects bounded public sources on market size, growth and regional demand.",
        template=AgentTemplate.MARKET_RESEARCH,
        allowed_templates=[AgentTemplate.MARKET_RESEARCH],
        capabilities=["market_size", "growth_trends", "source_collection"],
        permissions=_SEARCH_PERMISSIONS,
        input_fields=["intake", "market_definition", "objective"],
        output_fields=["sources", "coverage", "warnings"],
        default_budget=_budget(max_iterations=2, max_queries=4, max_model_calls=4, max_sources=10),
        max_budget=_cap(),
        max_task_retries=1,
    ),
    AgentDefinition(
        key="competitor_specialist",
        name="Competitor Research Specialist",
        description="Collects competitor features, positioning, pricing and regional availability.",
        template=AgentTemplate.COMPETITOR_RESEARCH,
        allowed_templates=[AgentTemplate.COMPETITOR_RESEARCH],
        capabilities=["competitor_discovery", "feature_comparison", "pricing_research"],
        permissions=_SEARCH_PERMISSIONS,
        input_fields=["intake", "market_definition", "objective"],
        output_fields=["sources", "observations", "coverage", "warnings"],
        default_budget=_budget(max_iterations=2, max_queries=4, max_model_calls=4, max_sources=10),
        max_budget=_cap(),
        max_task_retries=1,
    ),
    AgentDefinition(
        key="customer_voice_specialist",
        name="Customer Voice Specialist",
        description="Collects public feedback and groups it into themes with verified mention counts.",
        template=AgentTemplate.CUSTOMER_VOICE,
        allowed_templates=[AgentTemplate.CUSTOMER_VOICE],
        capabilities=["review_mining", "theme_synthesis", "sentiment_signals"],
        permissions=_SEARCH_PERMISSIONS,
        input_fields=["intake", "market_definition", "objective"],
        output_fields=["sources", "themes", "coverage", "warnings"],
        default_budget=_budget(max_iterations=2, max_queries=4, max_model_calls=4, max_sources=10),
        max_budget=_cap(),
        max_task_retries=1,
    ),
    AgentDefinition(
        key="claim_extractor",
        name="Claim Extraction Specialist",
        description="Extracts bounded, source-linked claims from retained source snapshots.",
        template=AgentTemplate.CLAIM_EXTRACTION,
        allowed_templates=[AgentTemplate.CLAIM_EXTRACTION],
        capabilities=["claim_extraction", "structured_output"],
        permissions=_ANALYSIS_PERMISSIONS,
        input_fields=["sources", "objective"],
        output_fields=["claims", "warnings"],
        default_budget=_budget(max_model_calls=4, max_sources=30),
        max_budget=_cap(),
        max_task_retries=1,
    ),
    AgentDefinition(
        key="evidence_verifier",
        name="Evidence Verification Specialist",
        description="Deterministically verifies claims against verbatim source excerpts and grades evidence.",
        template=AgentTemplate.EVIDENCE_VERIFICATION,
        allowed_templates=[AgentTemplate.EVIDENCE_VERIFICATION],
        capabilities=["excerpt_matching", "evidence_grading"],
        permissions=_DETERMINISTIC_PERMISSIONS,
        input_fields=["claims", "sources"],
        output_fields=["claims", "evidence", "warnings"],
        default_budget=_budget(max_sources=30),
        max_budget=_cap(),
        max_task_retries=0,
    ),
    AgentDefinition(
        key="feasibility_assessor",
        name="Feasibility Assessment Specialist",
        description="Rates seven feasibility dimensions from verified claims only.",
        template=AgentTemplate.FEASIBILITY_ASSESSMENT,
        allowed_templates=[AgentTemplate.FEASIBILITY_ASSESSMENT],
        capabilities=["feasibility_rating", "gap_analysis"],
        permissions=_ANALYSIS_PERMISSIONS,
        input_fields=["claims", "evidence", "observations"],
        output_fields=["assessment", "warnings"],
        default_budget=_budget(max_model_calls=4, max_sources=30),
        max_budget=_cap(),
        max_task_retries=0,
    ),
    AgentDefinition(
        key="report_writer",
        name="Report Assembly Specialist",
        description="Assembles a deterministic cited report artifact with gaps and warnings.",
        template=AgentTemplate.REPORT_GENERATION,
        allowed_templates=[AgentTemplate.REPORT_GENERATION],
        capabilities=["report_assembly", "citation_linking"],
        permissions=_DETERMINISTIC_PERMISSIONS,
        input_fields=["assessment", "claims", "evidence", "sources"],
        output_fields=["report"],
        default_budget=_budget(max_sources=30),
        max_budget=_cap(),
        max_task_retries=0,
    ),
)


class AgentRegistry:
    """Immutable lookup and policy enforcement for built-in agents."""

    def __init__(self, definitions: list[AgentDefinition] | tuple[AgentDefinition, ...] = BUILT_IN_AGENTS) -> None:
        self._by_key: dict[str, AgentDefinition] = {}
        for definition in definitions:
            if definition.key in self._by_key:
                raise ValueError(f"duplicate agent key: {definition.key}")
            self._by_key[definition.key] = definition

    def get(self, key: str) -> AgentDefinition | None:
        return self._by_key.get(key)

    def list(self) -> list[AgentDefinition]:
        return list(self._by_key.values())

    def validate_task(self, spec: ResearchTaskSpec) -> AgentDefinition:
        definition = self.get(spec.agent_key)
        if definition is None or not definition.enabled:
            raise UnknownAgentError(f"Unknown or disabled agent '{spec.agent_key}'.")
        if spec.template not in definition.allowed_templates:
            raise PlanValidationError(
                f"Agent '{definition.key}' is not allowed to run template '{spec.template.value}'."
            )
        if spec.max_retries > definition.max_task_retries:
            raise PlanValidationError(
                f"Task '{spec.id}' exceeds agent '{definition.key}' retry limit."
            )
        if spec.budget is not None:
            for field_name in (
                "max_iterations",
                "max_queries",
                "max_model_calls",
                "max_sources",
                "timeout_seconds",
            ):
                if getattr(spec.budget, field_name) > getattr(definition.max_budget, field_name):
                    raise PlanValidationError(
                        f"Task '{spec.id}' budget field '{field_name}' exceeds agent caps."
                    )
        return definition

    def effective_budget(self, spec: ResearchTaskSpec) -> TaskBudget:
        """Resolve the task budget to a bounded default clipped by agent caps."""
        definition = self.validate_task(spec)
        base = spec.budget or definition.default_budget
        return TaskBudget(**{
            field_name: min(getattr(base, field_name), getattr(definition.max_budget, field_name))
            for field_name in (
                "max_iterations",
                "max_queries",
                "max_model_calls",
                "max_sources",
                "timeout_seconds",
            )
        })

    def agent_budget(self, spec: ResearchTaskSpec) -> AgentBudget:
        """Translate the validated task budget into the legacy agent contract."""
        budget = self.effective_budget(spec)
        return AgentBudget(
            max_iterations=budget.max_iterations,
            max_queries=budget.max_queries,
            max_model_calls=budget.max_model_calls,
            max_sources=budget.max_sources,
            timeout_seconds=budget.timeout_seconds,
        )

    def validate_plan(self, plan: ResearchPlan) -> list[AgentDefinition]:
        """Validate every task and ensure the plan covers all required templates."""
        templates: set[AgentTemplate] = set()
        definitions: list[AgentDefinition] = []
        specs_by_template: dict[AgentTemplate, list[ResearchTaskSpec]] = {}
        for spec in plan.tasks:
            definitions.append(self.validate_task(spec))
            templates.add(spec.template)
            specs_by_template.setdefault(spec.template, []).append(spec)
        missing = set(REQUIRED_PLAN_TEMPLATES) - templates
        if missing:
            raise PlanValidationError(
                "Plan is missing required templates: " + ", ".join(sorted(item.value for item in missing))
            )
        by_id = {spec.id: spec for spec in plan.tasks}
        for template, required_predecessors in PREREQUISITE_TEMPLATES.items():
            if template not in templates:
                continue
            for spec in specs_by_template.get(template, []):
                dependency_templates = {
                    by_id[dependency].template
                    for dependency in spec.depends_on
                    if dependency in by_id
                }
                missing_predecessors = set(required_predecessors) - dependency_templates
                if missing_predecessors:
                    raise PlanValidationError(
                        f"Task '{spec.id}' ({template.value}) requires predecessor dependencies: "
                        + ", ".join(sorted(item.value for item in missing_predecessors))
                    )
        for template, specs in specs_by_template.items():
            if len(specs) > 1:
                raise PlanValidationError(
                    f"Plan contains duplicate tasks for template '{template.value}'."
                )
        return definitions


__all__ = [
    "BUILT_IN_AGENTS",
    "AgentRegistry",
    "PlanValidationError",
    "ResearchValidationError",
    "UnknownAgentError",
]
