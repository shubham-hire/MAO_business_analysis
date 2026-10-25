"""One real research run against the configured providers.

Usage (from the backend directory):

    .venv/bin/python scripts/live_run.py            # providers from backend/.env
    .venv/bin/python scripts/live_run.py --offline  # force offline providers

The script executes a full research run — intake, market confirmation, the
three concurrent agents, claim extraction, verification, assessment and report —
and prints stage budgets, usage, claim verification rates, the assessment and
the report so provider behavior can be inspected without the frontend. Nothing
is persisted: the run lives in an in-memory repository for this process only.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.agents.contracts import AgentBudget  # noqa: E402
from app.config import Settings, build_llm_provider, build_source_provider  # noqa: E402
from app.domain.run_service import RunService  # noqa: E402
from app.infrastructure.memory_repository import MemoryRunRepository  # noqa: E402
from app.orchestration.pipeline import DeterministicPipeline  # noqa: E402
from app.orchestration.runner import RunRunner  # noqa: E402
from app.providers.offline import UnavailableSourceProvider  # noqa: E402
from app.schemas import MarketDefinitionProposal, ProductIntake  # noqa: E402

SAMPLE_INTAKE = {
    "productName": "Local delivery marketplace",
    "productDescription": (
        "A delivery marketplace that lets independent local stores in India offer "
        "same-day delivery without building their own logistics."
    ),
    "targetCustomer": "Independent retailers",
    "region": "India",
    "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
    "competitors": ["Dunzo"],
    "additionalContext": "Focus on tier-2 cities.",
}

RULE = "─" * 78


def budget_from(settings: Settings, prefix: str) -> AgentBudget:
    return AgentBudget(
        max_iterations=getattr(settings, f"{prefix}_agent_max_iterations"),
        max_queries=getattr(settings, f"{prefix}_agent_max_queries"),
        max_model_calls=getattr(settings, f"{prefix}_agent_max_model_calls"),
        max_sources=getattr(settings, f"{prefix}_agent_max_sources"),
        timeout_seconds=getattr(settings, f"{prefix}_agent_timeout_seconds"),
    )


def print_stage_table(detail) -> None:
    print(RULE)
    print("STAGES")
    print(RULE)
    for stage in detail.stages:
        meta = f"{stage.query_count} queries · {stage.model_call_count} model calls · {stage.iterations} rounds"
        budget = " · budget exhausted" if stage.budget_exhausted else ""
        print(f"  {stage.name:<24} {stage.state:<10} {meta}{budget}")
        if stage.warning:
            print(f"      warning: {stage.warning}")
        if stage.error_code:
            print(f"      error: {stage.error_code}")
        if stage.coverage and stage.coverage.missing_dimensions:
            print(f"      missing: {', '.join(stage.coverage.missing_dimensions)}")


def print_claims(detail) -> None:
    print(RULE)
    print("CLAIMS")
    print(RULE)
    verified = [claim for claim in detail.claims if claim.verification_status.value == "verified"]
    unsupported = [claim for claim in detail.claims if claim.verification_status.value == "unsupported"]
    print(f"  {len(verified)} verified · {len(unsupported)} unsupported · {len(detail.evidence)} evidence records")
    for claim in detail.claims[:12]:
        grade = f" · grade {claim.evidence_grade.value}" if claim.evidence_grade else ""
        print(f"  [{claim.verification_status.value}{grade}] {claim.text[:100]}")
    if len(detail.claims) > 12:
        print(f"  … and {len(detail.claims) - 12} more")


def print_assessment(detail) -> None:
    print(RULE)
    print("ASSESSMENT")
    print(RULE)
    assessment = detail.assessment
    if assessment is None:
        print("  no assessment artifact")
        return
    print(f"  Overall: {assessment.overall_rating.value}")
    print(f"  {assessment.summary}")
    for item in assessment.items:
        citations = f" · cites {len(item.supporting_claim_ids)} claim(s)" if item.supporting_claim_ids else ""
        print(f"    {item.dimension.value:<34} {item.rating.value}{citations}")
    print(f"  Recommendation: {assessment.recommendation}")


def print_report(detail) -> None:
    print(RULE)
    print("REPORT")
    print(RULE)
    report = detail.report
    if report is None:
        print("  no report artifact")
        return
    print(f"  {report.title}  (partial={report.is_partial})")
    print(f"  {report.executive_summary}")
    for section in report.sections:
        print(f"    {section.dimension.value:<34} {section.rating.value} · {len(section.citations)} citation(s)")
    if report.voice_themes:
        print("  Customer voice:")
        for theme in report.voice_themes:
            print(f"    {theme.theme} — {theme.mention_count}/{theme.sample_size} sources ({theme.sentiment})")


async def execute(offline: bool) -> int:
    load_dotenv(BACKEND_DIR / ".env")
    if offline:
        os.environ["SOURCE_PROVIDER"] = "offline"
        os.environ["LLM_PROVIDER"] = "offline"
    settings = Settings.from_env()

    source_provider = UnavailableSourceProvider() if offline else build_source_provider(settings)
    llm_provider = None if offline else build_llm_provider(settings)
    print(f"source provider: {type(source_provider).__name__}")
    print(f"llm provider:    {type(llm_provider).__name__ if llm_provider else 'none (deterministic)'}")
    if offline is False and isinstance(source_provider, UnavailableSourceProvider):
        print("ERROR: Tavily is not configured; set TAVILY_API_KEY in backend/.env or pass --offline.")
        return 2

    service = RunService(MemoryRunRepository())
    market_budget = budget_from(settings, "market")
    customer_budget = budget_from(settings, "customer")
    pipeline = DeterministicPipeline(source_provider, llm_provider, market_budget, market_budget, customer_budget)
    runner = RunRunner(service, pipeline)

    summary = await service.create_run(ProductIntake.model_validate(SAMPLE_INTAKE), "live-run")
    proposal = summary.proposed_market_definition
    assert proposal is not None
    definition = MarketDefinitionProposal(
        category=proposal.category,
        included_boundaries=proposal.included_boundaries,
        excluded_boundaries=proposal.excluded_boundaries,
        competitors=proposal.competitors,
    )
    await service.confirm_market_definition(summary.id, "live-run", definition)

    print(RULE)
    print(f"RUNNING {summary.id} — market: {definition.category}")
    print(RULE)
    await runner.run(summary.id, "live-run")

    detail = await service.get_run(summary.id, "live-run")
    print(f"\nFINAL STATUS: {detail.status.value}")
    print(f"sources: {len(detail.sources)} · claims: {len(detail.claims)} · evidence: {len(detail.evidence)} · "
          f"verified: {detail.verified_claim_count} · observations: {len(detail.competitor_observations)} · "
          f"voice themes: {len(detail.voice_themes)}")
    if detail.warnings:
        print("warnings:")
        for warning in detail.warnings:
            print(f"  - [{warning.stage or 'run'}] {warning.message}")
    print_stage_table(detail)
    print_claims(detail)
    print_assessment(detail)
    print_report(detail)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Execute one research run and print the results.")
    parser.add_argument("--offline", action="store_true", help="force offline providers (no network)")
    args = parser.parse_args()
    return asyncio.run(execute(offline=args.offline))


if __name__ == "__main__":
    raise SystemExit(main())
