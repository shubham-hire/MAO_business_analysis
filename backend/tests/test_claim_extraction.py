"""Unit tests for the batched LLM claim-extraction agent."""

from __future__ import annotations

import pytest

from app.agents.claim_extraction import ClaimBatch, ClaimCandidate, ClaimExtractionAgent
from app.agents.contracts import AgentBudget, AgentContext
from app.domain.run_snapshot import RunSnapshot
from app.providers.offline import fixture_source
from app.providers.protocols import ProviderResponse
from app.schemas import ProductIntake, RunStatus


INTAKE = ProductIntake.model_validate({
    "productName": "Local delivery marketplace",
    "productDescription": "A delivery marketplace for independent local stores.",
    "targetCustomer": "Independent retailers",
    "region": "India",
    "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
})


def snapshot() -> RunSnapshot:
    return RunSnapshot(
        id="run-extract",
        owner_id="demo-user",
        intake=INTAKE,
        created_at="2026-10-26T00:00:00Z",
        updated_at="2026-10-26T00:00:00Z",
        status=RunStatus.RUNNING,
        market_definition="Local delivery market",
    )


def sources(count: int):
    return [
        fixture_source(f"Source {index}", f"Source {index} body: the market grew {index} percent in 2025.")
        for index in range(count)
    ]


def context_with(provider, llm) -> AgentContext:
    return AgentContext(run=snapshot(), source_provider=provider, llm_provider=llm)


class BatchLLM:
    """Returns one verbatim claim per source, recording each request."""

    def __init__(self, fail_when: str | None = None) -> None:
        self.fail_when = fail_when  # substring of user content that makes the call fail
        self.calls: list[str] = []

    async def generate_structured(self, _system: str, user: str, output_model, **_kwargs):
        assert output_model is ClaimBatch
        self.calls.append(user)
        if self.fail_when and self.fail_when in user:
            raise RuntimeError("provider exploded")
        source_ids = [
            line.split(" ")[1] for line in user.splitlines() if line.startswith("SOURCE ")
        ]
        text_by_id = {}
        for line in user.splitlines():
            if line.startswith("TEXT: "):
                pass
        # Rebuild claims from the prompt text: each SOURCE block's TEXT line.
        current_id = None
        excerpts: dict[str, str] = {}
        for line in user.splitlines():
            if line.startswith("SOURCE "):
                current_id = line.split(" ")[1]
            elif line.startswith("TEXT: ") and current_id:
                excerpts[current_id] = line[len("TEXT: "):]
        claims = [
            ClaimCandidate(
                source_id=source_id,
                text=excerpts[source_id],
                subject="Local delivery marketplace",
                attribute="market_growth",
                region="India",
            )
            for source_id in source_ids
        ]
        return ProviderResponse(
            status="available", provider="fake-nvidia", value=ClaimBatch(claims=claims),
        )


@pytest.mark.asyncio
async def test_sources_are_batched_eight_per_call() -> None:
    llm = BatchLLM()
    ctx = context_with(None, llm)
    ctx.sources = sources(20)

    result = await ClaimExtractionAgent().run(ctx, AgentBudget(max_model_calls=4))

    assert len(llm.calls) == 3  # 8 + 8 + 4
    for call in llm.calls:
        assert call.count("\nSOURCE ") <= 8
    assert len(result.claims) == 20
    assert all(claim.text.startswith("Source ") for claim in result.claims)


@pytest.mark.asyncio
async def test_sources_beyond_the_model_budget_still_get_claims() -> None:
    llm = BatchLLM()
    ctx = context_with(None, llm)
    ctx.sources = sources(20)

    # Budget of one call: 8 sources go to the LLM, the other 12 must fall back
    # to deterministic extraction instead of vanishing.
    result = await ClaimExtractionAgent().run(ctx, AgentBudget(max_model_calls=1))

    assert len(llm.calls) == 1
    assert len(result.claims) == 20  # 8 LLM + 12 deterministic
    assert any("deterministic extraction was used" in warning.message for warning in result.warnings)


@pytest.mark.asyncio
async def test_failed_chunk_falls_back_deterministically() -> None:
    failing_source = sources(9)
    llm = BatchLLM(fail_when=failing_source[8].id)  # second chunk fails
    ctx = context_with(None, llm)
    ctx.sources = failing_source

    result = await ClaimExtractionAgent().run(ctx, AgentBudget(max_model_calls=2))

    assert len(llm.calls) == 2
    llm_claims = [claim for claim in result.claims if claim.stable_key.startswith("source:") is False]
    # 8 claims from the working chunk + 1 deterministic claim from the failed one.
    assert len(result.claims) == 9
    assert any("1 source(s)" in warning.message for warning in result.warnings)


@pytest.mark.asyncio
async def test_numeric_metadata_survives_into_claims() -> None:
    source = fixture_source(
        "Market note", "India last mile delivery market size was valued at USD 3533.56 million in 2023."
    )

    class NumericLLM(BatchLLM):
        async def generate_structured(self, system, user, output_model, **kwargs):
            from app.agents.claim_extraction import ClaimBatch as Batch

            self.calls.append(user)
            return ProviderResponse(
                status="available", provider="fake-nvidia",
                value=Batch(claims=[ClaimCandidate(
                    source_id=source.id,
                    text="India last mile delivery market size was valued at USD 3533.56 million in 2023",
                    subject="Local delivery marketplace",
                    attribute="market_size",
                    region="India",
                    year=2023,
                    value=3533.56,
                    unit="million USD",
                    currency="USD",
                )]),
            )

    ctx = context_with(None, NumericLLM())
    ctx.sources = [source]

    result = await ClaimExtractionAgent().run(ctx, AgentBudget(max_model_calls=1))

    assert len(result.claims) == 1
    claim = result.claims[0]
    assert claim.value == 3533.56
    assert claim.unit == "million USD"
    assert claim.year == 2023
    assert claim.currency == "USD"


@pytest.mark.asyncio
async def test_unknown_source_and_invalid_candidate_produce_warnings() -> None:
    good = fixture_source("Good note", "A verbatim claim about market growth.")

    class MixedLLM:
        async def generate_structured(self, _system, _user, output_model, **_kwargs):
            return ProviderResponse(
                status="available", provider="fake-nvidia",
                value=ClaimBatch(claims=[
                    ClaimCandidate(
                        source_id=good.id, text="A verbatim claim about market growth.",
                        subject="Product", attribute="market_growth",
                    ),
                    # References a source that was never supplied.
                    ClaimCandidate(
                        source_id="source-ghost", text="Ghost claim.", subject="Product", attribute="x",
                    ),
                    # Numeric claim missing unit/year/region fails Claim validation.
                    ClaimCandidate(
                        source_id=good.id, text="Another verbatim claim about market growth.",
                        subject="Product", attribute="market_size", value=100.0,
                    ),
                ]),
            )

    ctx = context_with(None, MixedLLM())
    ctx.sources = [good]

    result = await ClaimExtractionAgent().run(ctx, AgentBudget(max_model_calls=1))

    assert len(result.claims) == 1
    assert result.claims[0].text == "A verbatim claim about market growth."
    messages = " ".join(warning.message for warning in result.warnings)
    assert "unknown source" in messages
    assert "schema validation" in messages


@pytest.mark.asyncio
async def test_without_llm_the_agent_extracts_deterministically() -> None:
    ctx = context_with(None, None)
    ctx.sources = sources(3)

    result = await ClaimExtractionAgent().run(ctx, AgentBudget(max_model_calls=4))

    assert len(result.claims) == 3
    assert any("deterministic claim extraction was used" in w.message for w in result.warnings)


@pytest.mark.asyncio
async def test_no_sources_reports_partial() -> None:
    ctx = context_with(None, None)
    ctx.sources = []

    result = await ClaimExtractionAgent().run(ctx, AgentBudget(max_model_calls=4))

    assert result.status == "partial"
    assert result.claims == []
