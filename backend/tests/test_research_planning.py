"""Unit tests for Milestone 2 research schemas, registry and planner."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.domain.run_snapshot import RunSnapshot
from app.providers.protocols import ProviderResponse
from app.research.planner import deterministic_plan, propose_plan, task_batches
from app.research.registry import (
    BUILT_IN_AGENTS,
    AgentRegistry,
    PlanValidationError,
    UnknownAgentError,
)
from app.research.schemas import (
    REQUIRED_PLAN_TEMPLATES,
    AgentDefinition,
    AgentTemplate,
    ResearchPlan,
    ResearchPlanDraft,
    ResearchTaskSpec,
    ResearchTaskStatus,
    TaskBudget,
)
from app.schemas import ProductIntake, RunStatus
from app.workspace.schemas import IntentClassification


def run_snapshot() -> RunSnapshot:
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return RunSnapshot(
        id="run-test",
        owner_id="user-1",
        intake=ProductIntake.model_validate({
            "productName": "Local delivery marketplace",
            "productDescription": "A delivery marketplace for independent local stores.",
            "targetCustomer": "Independent retailers",
            "region": "India",
            "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
            "competitors": ["Store A"],
        }),
        created_at=now,
        updated_at=now,
        status=RunStatus.DRAFT,
        market_definition="Local delivery market",
    )


def budget(**overrides: int | float) -> TaskBudget:
    values = {
        "max_iterations": 1,
        "max_queries": 2,
        "max_model_calls": 2,
        "max_sources": 5,
        "timeout_seconds": 30.0,
    }
    values.update(overrides)
    return TaskBudget(**values)


class ScriptedPlanProvider:
    def __init__(self, value: object, *, status: str = "available") -> None:
        self.value = value
        self.status = status
        self.calls: list[dict] = []

    async def generate_structured(self, system_prompt, user_content, output_model, *, max_attempts=None):
        self.calls.append({"system": system_prompt, "user": user_content, "model": output_model, "max_attempts": max_attempts})
        return ProviderResponse(status=self.status, provider="scripted", value=self.value)


def test_research_schemas_enforce_camel_case_and_unknown_fields() -> None:
    spec = ResearchTaskSpec.model_validate({
        "id": "market",
        "title": "  Market  ",
        "objective": "  Collect market evidence  ",
        "agentKey": "market_specialist",
        "template": "market_research",
        "dependsOn": ["  ", "claims"],
        "focus": ["India", "India", "  "],
        "maxRetries": 1,
    })
    assert spec.agent_key == "market_specialist"
    assert spec.title == "Market"
    assert spec.depends_on == ["claims"]
    assert spec.focus == ["India"]
    assert spec.model_dump(by_alias=True)["agentKey"] == "market_specialist"

    with pytest.raises(ValidationError):
        ResearchTaskSpec.model_validate({"id": "x", "unexpected": True})
    with pytest.raises(ValidationError):
        TaskBudget.model_validate({
            "max_iterations": 6,
            "max_queries": 2,
            "max_model_calls": 2,
            "max_sources": 5,
            "timeout_seconds": 30,
        })
    with pytest.raises(ValueError):
        ResearchTaskStatus("unknown")


def test_agent_definition_validates_budgets_and_template_allowlist() -> None:
    for definition in BUILT_IN_AGENTS:
        assert definition.template in definition.allowed_templates
        assert definition.capabilities
        assert definition.permissions

    base = BUILT_IN_AGENTS[0].model_dump()
    with pytest.raises(ValidationError):
        AgentDefinition.model_validate({**base, "allowed_templates": ["customer_voice"]})
    with pytest.raises(ValidationError):
        AgentDefinition.model_validate({
            **base,
            "default_budget": {**base["default_budget"], "max_queries": 99},
        })
    with pytest.raises(ValidationError):
        AgentDefinition.model_validate({**base, "capabilities": ["  ", ""]})


def test_research_plan_rejects_cycles_duplicates_and_unknown_dependencies() -> None:
    plan = deterministic_plan(run_snapshot(), "Research pricing in India")
    assert ResearchPlan.model_validate(plan.model_dump(mode="json")) == plan

    data = plan.model_dump()
    with pytest.raises(ValidationError, match="unique"):
        ResearchPlan.model_validate({**data, "tasks": [*data["tasks"], data["tasks"][0]]})
    with pytest.raises(ValidationError, match="unknown task"):
        ResearchPlan.model_validate({
            **data,
            "tasks": [{**data["tasks"][0], "depends_on": ["missing"]}, *data["tasks"][1:]],
        })
    with pytest.raises(ValidationError, match="cannot depend on itself"):
        ResearchPlan.model_validate({
            **data,
            "tasks": [{**data["tasks"][0], "depends_on": ["market"]}, *data["tasks"][1:]],
        })
    cyclic = [
        {**data["tasks"][0], "depends_on": ["competitors"]},
        {**data["tasks"][1], "depends_on": ["market"]},
        *data["tasks"][2:],
    ]
    with pytest.raises(ValidationError, match="cycle"):
        ResearchPlan.model_validate({**data, "tasks": cyclic})


def test_registry_validates_task_templates_budgets_and_retries() -> None:
    registry = AgentRegistry()
    assert len(registry.list()) == len(REQUIRED_PLAN_TEMPLATES) == 7
    plan = deterministic_plan(run_snapshot(), "Research pricing in India")
    assert len(registry.validate_plan(plan)) == 7

    with pytest.raises(UnknownAgentError):
        registry.validate_task(plan.tasks[0].model_copy(update={"agent_key": "ghost_agent"}))
    with pytest.raises(PlanValidationError, match="not allowed"):
        registry.validate_task(plan.tasks[0].model_copy(update={"template": AgentTemplate.CUSTOMER_VOICE}))
    with pytest.raises(PlanValidationError, match="budget field"):
        registry.validate_task(plan.tasks[0].model_copy(update={"budget": budget(max_sources=31)}))
    with pytest.raises(PlanValidationError, match="retry limit"):
        registry.validate_task(plan.tasks[-1].model_copy(update={"max_retries": 1}))

    with pytest.raises(PlanValidationError, match="budget field"):
        registry.effective_budget(
            plan.tasks[0].model_copy(update={"budget": budget(max_queries=13, timeout_seconds=250)})
        )

    default_clipped = registry.effective_budget(plan.tasks[0])
    assert default_clipped.max_queries <= registry.get("market_specialist").max_budget.max_queries
    legacy = registry.agent_budget(plan.tasks[0])
    assert legacy.max_sources == default_clipped.max_sources


def test_registry_rejects_incomplete_plan_and_missing_prerequisites() -> None:
    registry = AgentRegistry()
    plan = deterministic_plan(run_snapshot(), "Research pricing in India")
    tasks = [task for task in plan.tasks if task.template != AgentTemplate.CUSTOMER_VOICE]
    with pytest.raises(PlanValidationError, match="missing required templates"):
        registry.validate_plan(plan.model_copy(update={"tasks": tasks}))
    with pytest.raises(PlanValidationError, match="requires predecessor dependencies"):
        registry.validate_plan(plan.model_copy(update={
            "tasks": [
                task.model_copy(update={"depends_on": []})
                if task.template == AgentTemplate.CLAIM_EXTRACTION else task
                for task in plan.tasks
            ]
        }))


def test_deterministic_plan_batches_respect_dependencies() -> None:
    plan = deterministic_plan(run_snapshot(), "Research pricing in India")
    batches = task_batches(plan)
    assert [len(batch) for batch in batches] == [3, 1, 1, 1, 1]
    assert [task.id for task in batches[0]] == ["competitors", "customers", "market"]
    assert [task.id for task in batches[1]] == ["claims"]
    assert [task.id for task in batches[2]] == ["evidence"]
    assert [task.id for task in batches[3]] == ["assessment"]
    assert [task.id for task in batches[4]] == ["report"]
    assert any("Financial" in warning for warning in plan.warnings)


@pytest.mark.asyncio
async def test_llm_plan_proposal_is_validated_and_accepted() -> None:
    plan = deterministic_plan(run_snapshot(), "Research pricing in India")
    draft = ResearchPlanDraft(
        objective=plan.objective,
        rationale="Model-proposed plan",
        tasks=plan.tasks,
    )
    provider = ScriptedPlanProvider(draft)
    proposed = await propose_plan(run_snapshot(), "Research pricing in India", provider, AgentRegistry())
    assert proposed.planner == "llm"
    assert proposed.rationale == "Model-proposed plan"
    assert provider.calls[0]["model"] is ResearchPlanDraft
    assert provider.calls[0]["max_attempts"] == 1


@pytest.mark.asyncio
async def test_invalid_or_failed_llm_plan_falls_back_deterministically() -> None:
    run = run_snapshot()
    registry = AgentRegistry()
    # Fake intent provider returns the wrong model -> strict validation rejects it.
    wrong_model = ScriptedPlanProvider(
        IntentClassification(intent="general_conversation", confidence=0.9, reason="fake")
    )
    first = await propose_plan(run, "Research pricing in India", wrong_model, registry)
    assert first.planner == "deterministic"
    assert len(first.tasks) == 7
    assert any("deterministic research plan" in warning for warning in first.warnings)

    # A valid schema but out-of-policy plan (unknown agent) must also fall back.
    plan = deterministic_plan(run, "Research pricing in India")
    bad_draft = ResearchPlanDraft(
        objective=plan.objective,
        tasks=[task.model_copy(update={"agent_key": "ghost_agent"}) for task in plan.tasks],
    )
    bad_provider = ScriptedPlanProvider(bad_draft)
    second = await propose_plan(run, "Research pricing in India", bad_provider, registry)
    assert second.planner == "deterministic"

    unavailable = ScriptedPlanProvider(None, status="failed")
    third = await propose_plan(run, "Research pricing in India", unavailable, registry)
    assert third.planner == "deterministic"


@pytest.mark.asyncio
async def test_slow_llm_plan_times_out_and_falls_back(monkeypatch) -> None:
    import asyncio
    import app.research.planner as planner_module

    class HangingProvider:
        async def generate_structured(self, *_args, **_kwargs):
            await asyncio.sleep(2.0)

    monkeypatch.setattr(planner_module, "PLAN_TIMEOUT_SECONDS", 0.05)
    result = await propose_plan(run_snapshot(), "Research pricing in India", HangingProvider(), AgentRegistry())
    assert result.planner == "deterministic"
    assert any("deterministic research plan" in warning for warning in result.warnings)
