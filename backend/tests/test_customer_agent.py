from __future__ import annotations

from typing import Any

import pytest

from app.agents.contracts import AgentBudget, AgentContext
from app.agents.customer_voice import MIN_THEME_MENTIONS, MIN_VOICE_SAMPLE_SOURCES, CustomerVoiceAgent, ThemeBatch, ThemeCandidate, ThemeExcerpt, _validate_themes
from app.agents.market_research import CoverageDecision, SearchPlan
from app.domain.run_snapshot import RunSnapshot
from app.providers.offline import StaticFixtureSourceProvider, fixture_source
from app.providers.protocols import ProviderResponse
from app.schemas import MarketDefinitionProposal, ProductIntake, RunStatus, VoiceExcerpt


def intake() -> ProductIntake:
    return ProductIntake.model_validate({
        "productName": "Local delivery marketplace",
        "productDescription": "A delivery marketplace for independent local stores.",
        "targetCustomer": "Independent retailers",
        "region": "India",
        "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
    })


def definition() -> MarketDefinitionProposal:
    return MarketDefinitionProposal(
        category="Local delivery market",
        included_boundaries="Independent retailers in India",
        excluded_boundaries="Enterprise-only offerings",
        competitors=[],
    )


def snapshot() -> RunSnapshot:
    return RunSnapshot(
        id="run-voice",
        owner_id="demo-user",
        intake=intake(),
        created_at="2026-10-25T00:00:00Z",
        updated_at="2026-10-25T00:00:00Z",
        status=RunStatus.RUNNING,
        market_definition="Local delivery market",
        confirmed_market_definition=definition(),
    )


def context(provider, llm=None) -> AgentContext:
    return AgentContext(run=snapshot(), source_provider=provider, llm_provider=llm)


def voice_source(title: str, text: str):
    return fixture_source(title, text)


BUDGET = AgentBudget(max_iterations=1, max_queries=2, max_model_calls=4, max_sources=10, timeout_seconds=30)


def test_deterministic_themes_count_sources_and_respect_minimum_mentions() -> None:
    sources = [
        voice_source("Review A", "Customers say the price is too expensive for small shops."),
        voice_source("Review B", "Pricing and fees keep going up, very expensive."),
        voice_source("Review C", "The delivery was late twice and support never replied."),
        voice_source("Review D", "Late delivery again; the interface is easy though."),
    ]
    agent = CustomerVoiceAgent()

    themes = agent._deterministic_themes(sources)

    by_theme = {theme.theme: theme for theme in themes}
    assert "pricing concerns" in by_theme
    assert by_theme["pricing concerns"].mention_count == 2
    assert by_theme["pricing concerns"].sample_size == 4
    assert set(by_theme["pricing concerns"].source_ids) == {sources[0].id, sources[1].id}
    assert "delivery and reliability" in by_theme
    # Single-source buckets never reach the two-mention floor.
    assert all(theme.mention_count >= MIN_THEME_MENTIONS for theme in themes)


@pytest.mark.asyncio
async def test_agent_refuses_to_summarise_below_minimum_sample() -> None:
    sources = [voice_source("Only review", "The price is expensive and delivery was late.")]
    provider = StaticFixtureSourceProvider(sources)
    result = await CustomerVoiceAgent().run(context(provider), BUDGET)

    assert result.themes == []
    assert any("below the minimum" in warning.message for warning in result.warnings)
    assert result.sources  # sources are still retained for claim extraction


@pytest.mark.asyncio
async def test_offline_agent_produces_themes_from_fixtures() -> None:
    sources = [
        voice_source("Review A", "Customers say the price is too expensive for small shops."),
        voice_source("Review B", "Pricing and fees keep going up."),
        voice_source("Review C", "Delivery was late; support never replied."),
        voice_source("Review D", "Late delivery again."),
    ]
    result = await CustomerVoiceAgent().run(context(StaticFixtureSourceProvider(sources)), BUDGET)

    assert result.sources
    assert result.themes
    assert all(theme.mention_count >= MIN_THEME_MENTIONS for theme in result.themes)
    assert all(theme.sample_size == len(result.sources) for theme in result.themes)


def test_validate_themes_drops_fabricated_excerpts_and_low_mentions() -> None:
    real_source = voice_source("Review A", "Customers say the price is too expensive for small shops.")
    other_source = voice_source("Review B", "Pricing and fees keep going up.")
    batch = ThemeBatch(themes=[
        ThemeCandidate(
            theme="pricing concerns",
            summary="Price is a recurring complaint.",
            sentiment="negative",
            excerpts=[
                ThemeExcerpt(source_id=real_source.id, excerpt="the price is too expensive"),
                ThemeExcerpt(source_id=other_source.id, excerpt="Pricing and fees keep going up."),
                ThemeExcerpt(source_id="source-fabricated", excerpt="This source does not exist."),
            ],
        ),
        ThemeCandidate(
            theme="support experience",
            summary="One mention only.",
            excerpts=[ThemeExcerpt(source_id=real_source.id, excerpt="price is too expensive")],
        ),
        ThemeCandidate(
            theme="invented theme",
            summary="Nothing in the sources.",
            excerpts=[ThemeExcerpt(source_id=real_source.id, excerpt="totally made up text")],
        ),
    ])

    themes = _validate_themes(batch.themes, [real_source, other_source])

    assert len(themes) == 1
    theme = themes[0]
    assert theme.theme == "pricing concerns"
    assert theme.mention_count == 2
    assert theme.sentiment == "negative"
    assert all(isinstance(excerpt, VoiceExcerpt) for excerpt in theme.excerpts)


class VoiceLLM:
    """Structured LLM fake: plans queries, reviews coverage, proposes themes."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def generate_structured(self, _system: str, _user: str, output_model, **_kwargs):
        self.calls.append(output_model.__name__)
        if output_model is SearchPlan:
            return ProviderResponse(
                status="available", provider="fake-nvidia",
                value=SearchPlan(queries=["local delivery customer reviews India"]),
            )
        if output_model is CoverageDecision:
            return ProviderResponse(
                status="available", provider="fake-nvidia",
                value=CoverageDecision(
                    action="stop",
                    covered_dimensions=["demand_signal", "pain_points"],
                    missing_dimensions=["satisfaction"],
                    summary="Satisfaction evidence is missing.",
                ),
            )
        if output_model is ThemeBatch:
            return ProviderResponse(
                status="available", provider="fake-nvidia",
                value=ThemeBatch(themes=[ThemeCandidate(theme="placeholder", excerpts=[])])
            )
        raise AssertionError(f"Unexpected output model: {output_model.__name__}")


@pytest.mark.asyncio
async def test_llm_path_plans_reviews_coverage_and_extracts_themes() -> None:
    sources = [
        voice_source("Review A", "Customers say the price is too expensive for small shops."),
        voice_source("Review B", "Pricing and fees keep going up."),
        voice_source("Review C", "Delivery was late; support never replied."),
    ]
    llm = VoiceLLM()
    result = await CustomerVoiceAgent().run(context(StaticFixtureSourceProvider(sources), llm), BUDGET)

    assert llm.calls.count("SearchPlan") == 1
    assert llm.calls.count("CoverageDecision") == 1
    assert llm.calls.count("ThemeBatch") == 1
    assert result.query_count == 1
    assert result.model_call_count == 3
    # The placeholder theme has no verifiable excerpts, so it is dropped and the
    # deterministic keyword themes are not mixed in behind an LLM response.
    assert result.themes == []
    assert result.coverage is not None
    assert result.coverage.missing_dimensions == ["satisfaction"]


@pytest.mark.asyncio
async def test_llm_themes_survive_when_excerpts_verify() -> None:
    real = voice_source("Review A", "Customers say the price is too expensive for small shops.")
    other = voice_source("Review B", "Pricing and fees keep going up.")
    third = voice_source("Review C", "Delivery was late.")
    fourth = voice_source("Review D", "Late delivery again.")

    class ThemeLLM(VoiceLLM):
        async def generate_structured(self, _system: str, _user: str, output_model, **_kwargs):
            self.calls.append(output_model.__name__)
            if output_model is ThemeBatch:
                return ProviderResponse(
                    status="available", provider="fake-nvidia",
                    value=ThemeBatch(themes=[ThemeCandidate(
                        theme="pricing concerns",
                        summary="Price is a recurring complaint.",
                        sentiment="negative",
                        excerpts=[
                            ThemeExcerpt(source_id=real.id, excerpt="the price is too expensive"),
                            ThemeExcerpt(source_id=other.id, excerpt="Pricing and fees keep going up."),
                        ],
                    )]),
                )
            return await super().generate_structured(_system, _user, output_model, **_kwargs)

    llm = ThemeLLM()
    result = await CustomerVoiceAgent().run(context(StaticFixtureSourceProvider([real, other, third, fourth]), llm), BUDGET)

    assert len(result.themes) == 1
    theme = result.themes[0]
    assert theme.theme == "pricing concerns"
    assert theme.mention_count == 2
    assert theme.sample_size == 4
    assert theme.sentiment == "negative"
