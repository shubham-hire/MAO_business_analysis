"""Shared vetted template execution used by research plans and user agents.

Only the seven registered templates can run. Concrete agents stay inside the
backend's reviewed code; no user-supplied code or arbitrary tools are loaded.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.agents.claim_extraction import ClaimExtractionAgent
from app.agents.competitor_research import CompetitorResearchAgent
from app.agents.contracts import AgentBudget, AgentContext, AgentResult
from app.agents.customer_voice import CustomerVoiceAgent
from app.agents.market_research import MarketResearchAgent
from app.agents.context import make_context
from app.domain.run_snapshot import STAGE_NAMES, RunSnapshot
from app.orchestration.assessment import assess_feasibility
from app.orchestration.pipeline import DeterministicPipeline
from app.orchestration.report import generate_report
from app.orchestration.stages import StageOutput, verify_claims
from app.providers.offline import UnavailableSourceProvider
from app.providers.protocols import LLMProvider, SourceProvider
from app.research.schemas import AgentTemplate
from app.schemas import (
    AssessmentArtifact,
    Claim,
    CompetitorObservation,
    CustomerVoiceTheme,
    EvidenceRecord,
    ReportArtifact,
    SourceSnapshot,
)


@dataclass
class ExecutionState:
    sources: list[SourceSnapshot] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)
    evidence: list[EvidenceRecord] = field(default_factory=list)
    observations: list[CompetitorObservation] = field(default_factory=list)
    themes: list[CustomerVoiceTheme] = field(default_factory=list)
    stage_outputs: dict[str, StageOutput] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    assessment: AssessmentArtifact | None = None
    report: ReportArtifact | None = None
    report_available: bool = False

    def add_warning(self, message: str | None) -> None:
        if message and message not in self.warnings:
            self.warnings.append(message)


class StageExecutor:
    def __init__(
        self,
        source_provider: SourceProvider | None = None,
        llm_provider: LLMProvider | None = None,
    ) -> None:
        self.source_provider = source_provider or UnavailableSourceProvider()
        self.llm_provider = llm_provider

    async def execute(
        self,
        run: RunSnapshot,
        spec,
        budget: AgentBudget,
        state: ExecutionState,
        *,
        source_provider: SourceProvider | None = None,
        llm_provider: LLMProvider | None = None,
        focus_terms: list[str] | None = None,
    ) -> StageOutput:
        template = spec.template
        sources_provider = source_provider or self.source_provider
        model_provider = llm_provider if llm_provider is not None else self.llm_provider
        context: AgentContext = make_context(
            run, sources_provider, model_provider, focus_terms=focus_terms
        )
        provider_name = "tavily" if type(sources_provider).__name__ == "TavilySourceProvider" else "source"
        llm_name = "nvidia" if model_provider is not None else "deterministic"

        if template in {
            AgentTemplate.MARKET_RESEARCH,
            AgentTemplate.COMPETITOR_RESEARCH,
            AgentTemplate.CUSTOMER_VOICE,
        }:
            agent = {
                AgentTemplate.MARKET_RESEARCH: MarketResearchAgent,
                AgentTemplate.COMPETITOR_RESEARCH: CompetitorResearchAgent,
                AgentTemplate.CUSTOMER_VOICE: CustomerVoiceAgent,
            }[template]()
            result: AgentResult = await agent.run(context, budget)
            return DeterministicPipeline._agent_stage_output(result, _stage_name(template), provider_name)

        if template == AgentTemplate.CLAIM_EXTRACTION:
            if not state.sources:
                return StageOutput(name="claim_extraction", state="skipped", warning="No source inputs were available.")
            context = make_context(
                run, sources_provider, model_provider, sources=state.sources, focus_terms=focus_terms
            )
            result = await ClaimExtractionAgent().run(context, budget)
            return DeterministicPipeline._agent_stage_output(result, "claim_extraction", llm_name)

        if template == AgentTemplate.EVIDENCE_VERIFICATION:
            if not state.claims:
                return StageOutput(name="evidence_verification", state="skipped", warning="No claims were available.")
            output = verify_claims(state.claims, state.sources)
            state.add_warning(output.warning)
            return output

        if template == AgentTemplate.FEASIBILITY_ASSESSMENT:
            return await assess_feasibility(
                run, state.claims, state.evidence, state.observations, model_provider
            )

        if template == AgentTemplate.REPORT_GENERATION:
            if state.assessment is None:
                return StageOutput(
                    name="report_generation",
                    state="skipped",
                    warning="No assessment artifact was produced, so no report can be generated.",
                )
            stage_results = [
                state.stage_outputs.get(name)
                or StageOutput(name=name, state="skipped", warning="Stage was not executed.")
                for name in STAGE_NAMES
            ]
            return generate_report(
                run.intake.product_name or "Untitled product idea",
                run.market_definition,
                state.assessment,
                state.claims,
                state.evidence,
                state.sources,
                state.observations,
                state.warnings,
                stage_results,
                state.themes,
            )

        raise ValueError(f"Unsupported research template: {template.value}")


def _stage_name(template: AgentTemplate) -> str:
    from app.research.schemas import TEMPLATE_STAGE

    return TEMPLATE_STAGE[template]


__all__ = ["ExecutionState", "StageExecutor"]
