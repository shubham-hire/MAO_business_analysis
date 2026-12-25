"""Dependency-aware research planning with validated optional LLM proposals.

A deterministic plan is always available. When an LLM provider is configured it
may propose a `ResearchPlanDraft`, but that proposal is accepted only if it
passes strict schema validation, dependency/cycle checks and registry policy;
otherwise the deterministic plan is used with an explicit warning.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from app.domain.run_snapshot import RunSnapshot
from app.research.registry import AgentRegistry, ResearchValidationError
from app.research.schemas import (
    AgentTemplate,
    ResearchPlan,
    ResearchPlanDraft,
    ResearchTaskSpec,
)
_logger = logging.getLogger(__name__)
PLAN_TIMEOUT_SECONDS = 15.0

_PLAN_SYSTEM_PROMPT = """Propose a bounded research plan for product feasibility.
Return JSON matching the provided schema with 7 tasks, one for each template:
market_research, competitor_research, customer_voice, claim_extraction,
evidence_verification, feasibility_assessment, report_generation.
Use agent keys: market_specialist, competitor_specialist, customer_voice_specialist,
claim_extractor, evidence_verifier, feasibility_assessor, report_writer.
The first three tasks have no dependencies; claim_extraction depends on all three;
evidence_verification depends on claim_extraction; feasibility_assessment depends
on evidence_verification; report_generation depends on feasibility_assessment.
Do not invent sources, findings, URLs or extra agents. Do not set budgets above
default limits. Keep objectives and focus phrases concise and factual."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _focus(run: RunSnapshot, objective: str) -> list[str]:
    focus: list[str] = []
    for value in (run.intake.product_name, run.intake.target_customer, run.intake.region):
        if value and value.strip():
            focus.append(" ".join(value.strip().split())[:120])
    if objective.strip():
        focus.append(" ".join(objective.strip().split())[:120])
    return focus[:12]


def deterministic_plan(run: RunSnapshot, objective: str) -> ResearchPlan:
    """Build the fixed, dependency-ordered built-in research plan."""
    focus = _focus(run, objective)
    product = run.intake.product_name or "the product"
    region = run.intake.region or "the selected region"
    tasks = [
        ResearchTaskSpec(
            id="market",
            title="Market statistics and growth",
            objective=f"Collect bounded public evidence on {product} market size, growth and demand in {region}.",
            agent_key="market_specialist",
            template=AgentTemplate.MARKET_RESEARCH,
            depends_on=[],
            focus=focus,
        ),
        ResearchTaskSpec(
            id="competitors",
            title="Competitor landscape",
            objective=f"Collect source-linked competitor features, positioning and pricing for {product} in {region}.",
            agent_key="competitor_specialist",
            template=AgentTemplate.COMPETITOR_RESEARCH,
            depends_on=[],
            focus=focus,
        ),
        ResearchTaskSpec(
            id="customers",
            title="Customer voice",
            objective=f"Collect public customer feedback about {product} and group verified mentions into themes.",
            agent_key="customer_voice_specialist",
            template=AgentTemplate.CUSTOMER_VOICE,
            depends_on=[],
            focus=focus,
        ),
        ResearchTaskSpec(
            id="claims",
            title="Claim extraction",
            objective="Extract bounded, source-linked claims from retained source snapshots.",
            agent_key="claim_extractor",
            template=AgentTemplate.CLAIM_EXTRACTION,
            depends_on=["market", "competitors", "customers"],
            focus=["verified_source_excerpts"],
        ),
        ResearchTaskSpec(
            id="evidence",
            title="Evidence verification",
            objective="Deterministically verify extracted claims against verbatim source text and grade evidence.",
            agent_key="evidence_verifier",
            template=AgentTemplate.EVIDENCE_VERIFICATION,
            depends_on=["claims"],
            focus=["verbatim_excerpt_match"],
        ),
        ResearchTaskSpec(
            id="assessment",
            title="Feasibility assessment",
            objective="Rate seven feasibility dimensions from verified claims only and list data gaps.",
            agent_key="feasibility_assessor",
            template=AgentTemplate.FEASIBILITY_ASSESSMENT,
            depends_on=["evidence"],
            focus=focus[:3],
        ),
        ResearchTaskSpec(
            id="report",
            title="Cited report assembly",
            objective="Assemble a deterministic cited report with ratings, evidence links, gaps and warnings.",
            agent_key="report_writer",
            template=AgentTemplate.REPORT_GENERATION,
            depends_on=["assessment"],
            focus=["verified_evidence_only"],
        ),
    ]
    return ResearchPlan(
        objective=objective.strip(),
        rationale="Deterministic built-in plan using registered evidence-first research agents.",
        tasks=tasks,
        planner="deterministic",
        warnings=[
            "Financial modelling and regulatory review are not covered by dedicated agents in this milestone; "
            "gaps are surfaced explicitly in the report."
        ],
        created_at=_utc_now(),
    )


def task_batches(plan: ResearchPlan) -> list[list[ResearchTaskSpec]]:
    """Return dependency-respecting batches of tasks that can run in parallel."""
    remaining = {task.id: task for task in plan.tasks}
    batches: list[list[ResearchTaskSpec]] = []
    completed: set[str] = set()
    while remaining:
        ready = [
            task for task in remaining.values()
            if all(dependency in completed for dependency in task.depends_on)
        ]
        if not ready:
            raise ResearchValidationError("Unable to order research tasks; dependency cycle detected.")
        batches.append(sorted(ready, key=lambda task: task.id))
        completed.update(task.id for task in ready)
        for task in ready:
            remaining.pop(task.id)
    return batches


async def propose_plan(
    run: RunSnapshot,
    objective: str,
    llm_provider: object | None,
    registry: AgentRegistry,
) -> ResearchPlan:
    """Try a strictly validated LLM proposal; fall back deterministically on any error."""
    fallback = deterministic_plan(run, objective)
    generator = getattr(llm_provider, "generate_structured", None)
    if not callable(generator):
        return fallback
    user_content = (
        f"Product: {run.intake.product_name or 'Not provided'}\n"
        f"Description: {run.intake.product_description[:1000]}\n"
        f"Target customer: {run.intake.target_customer}\n"
        f"Region: {run.intake.region}\n"
        f"Price range: {run.intake.price_range.currency} "
        f"{run.intake.price_range.minimum:g}-{run.intake.price_range.maximum:g}\n"
        f"Competitors: {', '.join(run.intake.competitors) or 'None provided'}\n"
        f"Market definition: {run.proposed_market_definition.category if run.proposed_market_definition else 'Not proposed'}\n"
        f"Research objective: {objective.strip()[:2000]}"
    )
    try:
        response = await asyncio.wait_for(
            generator(
                _PLAN_SYSTEM_PROMPT,
                user_content,
                ResearchPlanDraft,
                max_attempts=1,
            ),
            timeout=PLAN_TIMEOUT_SECONDS,
        )
        value = getattr(response, "value", None)
        if getattr(response, "status", None) != "available" or not isinstance(value, ResearchPlanDraft):
            raise ResearchValidationError("LLM plan proposal was unavailable or invalid.")
        candidate = ResearchPlan(
            objective=value.objective,
            rationale=value.rationale,
            tasks=value.tasks,
            planner="llm",
            warnings=list(fallback.warnings),
            created_at=_utc_now(),
        )
        registry.validate_plan(candidate)
        task_batches(candidate)
        return candidate
    except Exception as error:
        _logger.warning("Research plan proposal rejected (%s); using deterministic plan.", type(error).__name__)
        fallback.warnings.append(
            "The language-model plan proposal was not valid; the deterministic research plan was used."
        )
        return fallback
