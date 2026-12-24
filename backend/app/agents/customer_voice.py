"""Customer Voice Agent: themes and pain points from public feedback sources.

Runs the same bounded loop as the market agent (LLM query planning, source
collection, LLM coverage review, optional second round). Its distinguishing
output is a set of customer-voice themes with honest sample accounting:

- `sample_size` is the number of voice sources retained after collection.
- `mention_count` is computed deterministically: an excerpt only counts for a
  source when the source's stored text verifiably contains it. A model can
  propose themes but never the counts.
- Refusal rules: with fewer than `MIN_VOICE_SAMPLE_SOURCES` retained sources,
  no themes are summarised and a warning explains why. A theme with fewer than
  `MIN_THEME_MENTIONS` verified mentions is dropped.

When no LLM provider is available, themes come from deterministic keyword
buckets over the source text so the agent stays testable offline.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.agents.agent_support import ResearchAgentBase
from app.agents.contracts import AgentBudget, AgentBudgetLedger, AgentContext, AgentResult
from app.agents.market_research import CoverageDecision, SearchPlan
from app.providers.protocols import ProviderResponse
from app.providers.tavily import build_search_queries
from app.schemas import CoverageSnapshot, CustomerVoiceTheme, RunWarning, SourceSnapshot, VoiceExcerpt

CUSTOMER_DIMENSIONS = ("demand_signal", "pain_points", "feature_requests", "satisfaction")

MIN_VOICE_SAMPLE_SOURCES = 3
MIN_THEME_MENTIONS = 2

_THEME_BUCKETS: dict[str, tuple[str, ...]] = {
    "pricing concerns": ("price", "pricing", "expensive", "cost", "cheap", "fee"),
    "delivery and reliability": ("delivery", "shipping", "late", "delay", "reliab"),
    "support experience": ("support", "service", "help", "complaint", "response"),
    "product quality": ("quality", "defect", "broken", "durab", "works"),
    "ease of use": ("easy", "difficult", "usab", "interface", "confus"),
}


class ThemeExcerpt(BaseModel):
    source_id: str = Field(min_length=1, max_length=200)
    excerpt: str = Field(min_length=1, max_length=2000)


class ThemeCandidate(BaseModel):
    theme: str = Field(min_length=1, max_length=300)
    summary: str = Field(default="", max_length=1000)
    sentiment: str = Field(default="unknown", pattern=r"^(positive|negative|mixed|unknown)$")
    excerpts: list[ThemeExcerpt] = Field(default_factory=list, max_length=10)


class ThemeBatch(BaseModel):
    themes: list[ThemeCandidate] = Field(default_factory=list, max_length=6)


class CustomerVoiceAgent(ResearchAgentBase):
    name = "customer_voice"

    async def run(self, context: AgentContext, budget: AgentBudget) -> AgentResult:
        started_at = datetime.now(timezone.utc)
        ledger = AgentBudgetLedger(budget)
        warnings: list[RunWarning] = []
        usage: dict[str, int | float] = {}
        max_iterations = max(1, budget.max_iterations)
        sources_by_id: dict[str, SourceSnapshot] = {}
        coverage: CoverageSnapshot | None = None
        next_queries: list[str] | None = None
        budget_exhausted = False
        iterations_completed = 0

        for iteration in range(1, max_iterations + 1):
            if ledger.expired:
                budget_exhausted = True
                return self._result(started_at, ledger, sources_by_id, warnings, coverage, usage, iteration - 1, "customer_voice_timeout", True, [])
            iterations_completed = iteration

            fallback_queries = build_search_queries(
                context.run, self.name, limit=min(budget.max_queries, ledger.remaining_queries),
                focus_terms=context.focus_terms,
            )
            queries = next_queries or fallback_queries
            if iteration == 1 and context.llm_provider is not None and ledger.remaining_model_calls:
                planned, plan_usage, plan_warning = await self._plan_queries(context, fallback_queries, iteration, ledger)
                self._merge_usage(usage, plan_usage)
                queries = planned or fallback_queries
                if plan_warning:
                    warnings.append(plan_warning)

            queries = queries[: ledger.remaining_queries]
            if not queries or ledger.remaining_sources <= 0:
                budget_exhausted = True
                break

            try:
                response = await self._collect(context, queries, ledger)
            except asyncio.TimeoutError:
                budget_exhausted = True
                return self._result(started_at, ledger, sources_by_id, warnings, coverage, usage, iteration, "customer_voice_timeout", True, [])

            actual_query_count = len(queries)
            if response.usage and isinstance(response.usage.get("query_count"), (int, float)):
                actual_query_count = max(0, int(response.usage["query_count"]))
            ledger.record_queries(actual_query_count)
            if response.usage:
                self._merge_usage(usage, response.usage)
            if response.warning:
                warnings.append(RunWarning(stage=self.name, source=response.provider, message=response.warning))

            for source in response.value or []:
                if source.id in sources_by_id:
                    continue
                if ledger.remaining_sources <= 0:
                    budget_exhausted = True
                    break
                sources_by_id[source.id] = source
                ledger.record_sources(1)

            if context.llm_provider is None or not sources_by_id:
                break
            if ledger.remaining_model_calls <= 0:
                budget_exhausted = True
                break

            try:
                decision, decision_usage, decision_warning = await self._decide_coverage(
                    context, list(sources_by_id.values()), queries, iteration, ledger,
                )
            except asyncio.TimeoutError:
                budget_exhausted = True
                return self._result(started_at, ledger, sources_by_id, warnings, coverage, usage, iteration, "customer_voice_timeout", True, [])
            self._merge_usage(usage, decision_usage)
            if decision_warning:
                warnings.append(decision_warning)
            if decision is None:
                break

            coverage = CoverageSnapshot(
                summary=decision.summary,
                covered_dimensions=decision.covered_dimensions,
                missing_dimensions=decision.missing_dimensions,
            )
            if decision.action != "search" or iteration >= max_iterations:
                break
            next_queries = [" ".join(query.split())[:399].strip() for query in decision.queries if query.strip()]
            if not next_queries or ledger.remaining_queries <= 0:
                budget_exhausted = True
                break

        retained = list(sources_by_id.values())
        themes: list[CustomerVoiceTheme] = []
        if retained:
            themes, theme_usage, theme_warning = await self._extract_themes(context, retained, ledger)
            self._merge_usage(usage, theme_usage)
            if theme_warning:
                warnings.append(theme_warning)
        if not sources_by_id and not warnings:
            warnings.append(RunWarning(stage=self.name, message="Customer voice research returned no usable sources."))
        if coverage is None:
            coverage = self._deterministic_coverage(retained)
        return self._result(
            started_at, ledger, sources_by_id, warnings, coverage, usage,
            iterations_completed,
            "customer_voice_empty" if not sources_by_id else None,
            budget_exhausted,
            themes,
        )

    async def _plan_queries(
        self, context: AgentContext, fallback_queries: list[str], iteration: int, ledger: AgentBudgetLedger,
    ) -> tuple[list[str], dict[str, int | float], RunWarning | None]:
        assert context.llm_provider is not None
        prompt = (
            "Create a small, diverse search plan for public customer feedback "
            "(reviews, forum discussions, complaint threads). "
            "Queries must be concise, factual and under 400 characters. "
            "Do not include URLs, citations or answers."
        )
        user_content = (
            f"Market definition: {context.run.market_definition}\n"
            f"Region: {context.run.intake.region}\n"
            f"Target customer: {context.run.intake.target_customer}\n"
            f"Fallback queries: {fallback_queries}\n"
            f"This is bounded search iteration {iteration}."
        )
        try:
            response = await self._call_llm(context, prompt, user_content, SearchPlan, ledger)
        except asyncio.TimeoutError:
            raise
        except Exception:
            return fallback_queries, {}, RunWarning(
                stage=self.name, source="nvidia",
                message="NVIDIA query planning failed; deterministic queries were used.",
            )
        if response.status != "available" or not response.value:
            return fallback_queries, response.usage or {}, RunWarning(
                stage=self.name, source=response.provider,
                message=response.warning or "NVIDIA query planning returned no usable plan.",
            )
        queries = [" ".join(query.split())[:399].strip() for query in response.value.queries if query.strip()]
        return queries or fallback_queries, response.usage or {}, None

    async def _decide_coverage(
        self, context: AgentContext, sources: list[SourceSnapshot], previous_queries: list[str],
        iteration: int, ledger: AgentBudgetLedger,
    ) -> tuple[CoverageDecision | None, dict[str, int | float], RunWarning | None]:
        assert context.llm_provider is not None
        prompt = (
            "Review the collected customer feedback sources against the required voice dimensions. "
            "Choose search only when a bounded follow-up query can fill a meaningful gap; "
            "otherwise choose stop. Never invent facts or URLs."
        )
        source_text = "\n\n".join(
            f"SOURCE {source.id}\nTITLE: {source.title}\nTEXT: {(source.stored_text or source.permitted_excerpt or '')[:1800]}"
            for source in sources
        )
        user_content = (
            f"Required dimensions: {list(CUSTOMER_DIMENSIONS)}\n"
            f"Previous queries: {previous_queries}\n"
            f"Iteration: {iteration}\n{source_text}"
        )
        try:
            response = await self._call_llm(context, prompt, user_content, CoverageDecision, ledger)
        except asyncio.TimeoutError:
            raise
        except Exception:
            return None, {}, RunWarning(
                stage=self.name, source="nvidia",
                message="NVIDIA coverage review failed; collected sources were preserved.",
            )
        if response.status != "available" or not response.value:
            return None, response.usage or {}, RunWarning(
                stage=self.name, source=response.provider,
                message=response.warning or "NVIDIA coverage review returned no usable decision.",
            )
        return response.value, response.usage or {}, None

    async def _extract_themes(
        self, context: AgentContext, sources: list[SourceSnapshot], ledger: AgentBudgetLedger,
    ) -> tuple[list[CustomerVoiceTheme], dict[str, int | float], RunWarning | None]:
        sample_size = len(sources)
        if sample_size < MIN_VOICE_SAMPLE_SOURCES:
            return [], {}, RunWarning(
                stage=self.name,
                message=(
                    f"Customer voice sample of {sample_size} source(s) is below the minimum of "
                    f"{MIN_VOICE_SAMPLE_SOURCES}; themes were not summarised."
                ),
            )
        candidates: list[ThemeCandidate] | None = None
        usage: dict[str, int | float] = {}
        if context.llm_provider is not None and ledger.remaining_model_calls:
            prompt = (
                "Group recurring customer feedback into at most six themes. "
                "Each theme needs at least two excerpts copied verbatim from the source texts, "
                "each tagged with its SOURCE id. Never invent excerpts, counts or sources."
            )
            source_text = "\n\n".join(
                f"SOURCE {source.id}\nTITLE: {source.title}\nTEXT: {(source.stored_text or source.permitted_excerpt or '')[:1800]}"
                for source in sources
            )
            try:
                response = await self._call_llm(context, prompt, source_text, ThemeBatch, ledger)
                usage = response.usage or {}
                if response.status == "available" and isinstance(response.value, ThemeBatch):
                    candidates = response.value.themes
                elif response.warning:
                    return self._deterministic_themes(sources), usage, RunWarning(
                        stage=self.name, source=response.provider, message=response.warning,
                    )
            except asyncio.TimeoutError:
                raise
            except Exception:
                return self._deterministic_themes(sources), usage, RunWarning(
                    stage=self.name, source="nvidia",
                    message="NVIDIA theme extraction failed; deterministic keyword themes were used.",
                )
        if candidates is None:
            return self._deterministic_themes(sources), usage, None
        return _validate_themes(candidates, sources), usage, None

    @staticmethod
    def _deterministic_themes(sources: list[SourceSnapshot]) -> list[CustomerVoiceTheme]:
        sample_size = len(sources)
        mentions: dict[str, dict[str, str]] = {}
        for source in sources:
            text = (source.stored_text or source.permitted_excerpt or "").lower()
            if not text:
                continue
            for theme, keywords in _THEME_BUCKETS.items():
                match = next((keyword for keyword in keywords if keyword in text), None)
                if match is not None:
                    excerpt = _excerpt_around(source, match)
                    mentions.setdefault(theme, {})[source.id] = excerpt
        themes: list[CustomerVoiceTheme] = []
        for theme, by_source in mentions.items():
            if len(by_source) < MIN_THEME_MENTIONS:
                continue
            themes.append(CustomerVoiceTheme(
                theme=theme,
                summary=f"{len(by_source)} of {sample_size} retained sources mention {theme}.",
                mention_count=len(by_source),
                sample_size=sample_size,
                excerpts=[VoiceExcerpt(source_id=source_id, excerpt=excerpt) for source_id, excerpt in by_source.items()],
                source_ids=sorted(by_source),
                sentiment="unknown",
            ))
        return themes

    @staticmethod
    def _deterministic_coverage(sources: list[SourceSnapshot]) -> CoverageSnapshot:
        text = " ".join(
            f"{source.title} {source.stored_text or source.permitted_excerpt or ''}" for source in sources
        ).lower()
        keywords = {
            "demand_signal": ("demand", "adoption", "want", "need"),
            "pain_points": ("complaint", "problem", "issue", "pain", "frustrat"),
            "feature_requests": ("feature", "wish", "request", "would like"),
            "satisfaction": ("satisf", "happy", "disappoint", "recommend"),
        }
        covered = [dimension for dimension in CUSTOMER_DIMENSIONS if any(term in text for term in keywords[dimension])]
        return CoverageSnapshot(
            summary="Coverage estimated from retained source text.",
            covered_dimensions=covered,
            missing_dimensions=[dimension for dimension in CUSTOMER_DIMENSIONS if dimension not in covered],
        )

    def _result(
        self,
        started_at: datetime,
        ledger: AgentBudgetLedger,
        sources_by_id: dict[str, SourceSnapshot],
        warnings: list[RunWarning],
        coverage: CoverageSnapshot | None,
        usage: dict[str, int | float],
        iterations: int,
        error_code: str | None,
        budget_exhausted: bool,
        themes: list[CustomerVoiceTheme],
    ) -> AgentResult:
        if budget_exhausted:
            warnings.append(RunWarning(
                stage=self.name,
                message="Customer voice budget exhausted; retained artifacts may be incomplete.",
            ))
        unique_warnings = self._unique_warnings(warnings)
        if coverage is None:
            coverage = self._deterministic_coverage(list(sources_by_id.values()))
        if coverage.missing_dimensions and sources_by_id and error_code is None:
            error_code = "customer_voice_incomplete"
        status = "completed" if sources_by_id and not unique_warnings and not coverage.missing_dimensions else "partial"
        if not sources_by_id and error_code is None:
            error_code = "customer_voice_empty"
        return AgentResult(
            status=status,
            sources=list(sources_by_id.values()),
            themes=themes,
            warnings=unique_warnings,
            usage=usage,
            error_code=error_code,
            iterations=max(0, iterations),
            started_at=started_at,
            completed_at=datetime.now(timezone.utc),
            query_count=ledger.query_count,
            model_call_count=ledger.model_call_count,
            source_count=len(sources_by_id),
            coverage=coverage,
            budget_exhausted=budget_exhausted,
        )


def _validate_themes(candidates: list[ThemeCandidate], sources: list[SourceSnapshot]) -> list[CustomerVoiceTheme]:
    sample_size = len(sources)
    source_by_id = {source.id: source for source in sources}
    themes: list[CustomerVoiceTheme] = []
    for candidate in candidates:
        verified: dict[str, str] = {}
        for excerpt in candidate.excerpts:
            source = source_by_id.get(excerpt.source_id)
            if source is None:
                continue
            source_text = (source.stored_text or source.permitted_excerpt or "")
            if excerpt.excerpt.strip().lower() in source_text.lower():
                verified.setdefault(excerpt.source_id, excerpt.excerpt.strip())
        if len(verified) < MIN_THEME_MENTIONS:
            continue
        themes.append(CustomerVoiceTheme(
            theme=candidate.theme.strip()[:300],
            summary=candidate.summary.strip()[:1000],
            mention_count=len(verified),
            sample_size=sample_size,
            excerpts=[VoiceExcerpt(source_id=source_id, excerpt=excerpt) for source_id, excerpt in verified.items()],
            source_ids=sorted(verified),
            sentiment=candidate.sentiment,
        ))
    return themes


def _excerpt_around(source: SourceSnapshot, keyword: str) -> str:
    text = source.stored_text or source.permitted_excerpt or ""
    lowered = text.lower()
    index = lowered.find(keyword)
    if index < 0:
        return text[:200].strip()
    start = max(0, index - 80)
    end = min(len(text), index + 120)
    return text[start:end].strip()
