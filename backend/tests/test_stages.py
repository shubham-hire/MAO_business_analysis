"""Unit tests for the deterministic pipeline stage functions."""

from __future__ import annotations

import pytest

from app.orchestration.stages import collect_sources, extract_claims, verify_claims
from app.domain.run_snapshot import RunSnapshot
from app.providers.offline import StaticFixtureSourceProvider, fixture_source
from app.providers.protocols import ProviderResponse, SourceProvider
from app.schemas import Claim, ClaimType, EvidenceGrade, ProductIntake, RunStatus, SourceSnapshot, VerificationStatus


INTAKE = ProductIntake.model_validate({
    "productName": "Local delivery marketplace",
    "productDescription": "A delivery marketplace for independent local stores.",
    "targetCustomer": "Independent retailers",
    "region": "India",
    "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
})


def snapshot() -> RunSnapshot:
    return RunSnapshot(
        id="run-stages",
        owner_id="demo-user",
        intake=INTAKE,
        created_at="2026-10-25T00:00:00Z",
        updated_at="2026-10-25T00:00:00Z",
        status=RunStatus.RUNNING,
        market_definition="Local delivery market",
    )


def test_extract_claims_creates_one_stable_claim_per_source() -> None:
    first = fixture_source("Market note", "Independent retailers reported repeat delivery demand.")
    second = fixture_source("Demand note", "Retailers want same-day delivery.")

    output = extract_claims(snapshot(), [first, second])

    assert output.name == "claim_extraction"
    assert output.state == "completed"
    assert len(output.claims) == 2
    assert {claim.source_ids[0] for claim in output.claims} == {first.id, second.id}
    # Claim ids are derived from source ids, so re-extraction is stable.
    again = extract_claims(snapshot(), [first, second])
    assert [claim.id for claim in output.claims] == [claim.id for claim in again.claims]


def test_extract_claims_skips_sources_without_text_and_reports_partial() -> None:
    empty = fixture_source("Empty note", "text").model_copy(update={"stored_text": None, "permitted_excerpt": None})

    output = extract_claims(snapshot(), [empty])

    assert output.claims == []
    assert output.state == "partial"


def test_verify_claims_marks_unmatched_claims_unsupported() -> None:
    source = fixture_source("Market note", "Stored body text that does not contain the claim.")
    claim = Claim(
        id="claim-x",
        stable_key="source:claim-x",
        text="A claim about something entirely absent from the source.",
        subject="Local delivery marketplace",
        attribute="market_signal",
        region="India",
        claim_type=ClaimType.SOURCE_REPORTED_FACT,
        source_ids=[source.id],
    )

    output = verify_claims([claim], [source])

    assert output.state == "partial"
    assert output.evidence == []
    assert output.claims[0].verification_status is VerificationStatus.UNSUPPORTED
    assert output.claims[0].evidence_grade is None
    assert output.warning == "No claim excerpts matched stored source text."


def test_verify_claims_matches_against_permitted_excerpt_with_offsets() -> None:
    source = fixture_source("Excerpt note", "Stored body without the claim.").model_copy(
        update={"permitted_excerpt": "Allowed excerpt: repeat delivery demand grew."}
    )
    claim = Claim(
        id="claim-y",
        stable_key="source:claim-y",
        text="repeat delivery demand grew.",
        subject="Local delivery marketplace",
        attribute="market_signal",
        region="India",
        claim_type=ClaimType.SOURCE_REPORTED_FACT,
        source_ids=[source.id],
    )

    output = verify_claims([claim], [source])

    assert output.state == "completed"
    assert output.warning is None
    assert output.claims[0].verification_status is VerificationStatus.VERIFIED
    assert output.claims[0].evidence_grade is EvidenceGrade.C
    record = output.evidence[0]
    assert record.relation == "supports"
    assert record.excerpt_match == "exact"
    assert source.permitted_excerpt[record.start_offset:record.end_offset] == claim.text


class ExplodingSourceProvider(SourceProvider):
    async def collect(self, run, stage):
        raise RuntimeError("provider exploded")


class UnavailableSource(SourceProvider):
    async def collect(self, run, stage):
        return ProviderResponse(status="unavailable", provider="none", value=[], warning="providers are not configured")


@pytest.mark.asyncio
async def test_collect_sources_passes_provider_response_through() -> None:
    source = fixture_source("Market note", "Some stored text.")
    available = await collect_sources(snapshot(), "market_statistics", StaticFixtureSourceProvider([source]))
    assert available.state == "completed"
    assert available.provider == "offline_fixture"
    assert available.sources[0].id == source.id

    unavailable = await collect_sources(snapshot(), "market_statistics", UnavailableSource())
    assert unavailable.state == "partial"
    assert unavailable.warning == "providers are not configured"

    with pytest.raises(RuntimeError):
        await collect_sources(snapshot(), "market_statistics", ExplodingSourceProvider())


def test_evidence_grade_tiers_follow_domain_rules() -> None:
    from app.orchestration.stages import evidence_grade_for

    def graded(url: str) -> str:
        source = fixture_source("Note", "text").model_copy(update={"url": url})
        return evidence_grade_for(source).value

    # Grade A: official / primary sources.
    assert graded("https://www.census.gov/retail") == "A"
    assert graded("https://www.mospi.gov.in/report") == "A"
    assert graded("https://data.worldbank.org/indicator") == "A"
    assert graded("https://www.oecd.org/study") == "A"
    assert graded("https://www.ox.ac.uk/research") == "A"
    # Grade B: established research firms and major publishers.
    assert graded("https://www.statista.com/statistics/1") == "B"
    assert graded("https://www.grandviewresearch.com/india") == "B"
    assert graded("https://www.reuters.com/business") == "B"
    assert graded("https://blog.mordorintelligence.com/market") == "B"
    # Grade C: everything else that still verifies.
    assert graded("https://some-random-blog.example.com/post") == "C"
    assert graded("https://news.localpaper.example.in/story") == "C"


def test_verify_claims_assigns_domain_tier_grade() -> None:
    source = fixture_source("Market note", "India last-mile delivery market is projected to grow steadily.").model_copy(
        update={"url": "https://www.grandviewresearch.com/india-last-mile"}
    )
    claim = Claim(
        id="claim-graded",
        stable_key="source:claim-graded",
        text="India last-mile delivery market is projected to grow steadily.",
        subject="Local delivery marketplace",
        attribute="market_growth",
        region="India",
        claim_type=ClaimType.SOURCE_REPORTED_FACT,
        source_ids=[source.id],
    )

    output = verify_claims([claim], [source])

    assert output.claims[0].verification_status is VerificationStatus.VERIFIED
    assert output.claims[0].evidence_grade is EvidenceGrade.B
