"""Unit tests for the deterministic assessment rules."""

from __future__ import annotations

from app.orchestration.assessment import assess_feasibility
from app.providers.protocols import ProviderResponse
from app.domain.run_snapshot import RunSnapshot
from app.schemas import (
    Claim,
    ClaimType,
    CompetitorObservation,
    DimensionRating,
    EvidenceGrade,
    EvidenceRecord,
    ProductIntake,
    RunStatus,
    VerificationStatus,
)


INTAKE = ProductIntake.model_validate({
    "productName": "Local delivery marketplace",
    "productDescription": "A delivery marketplace for independent local stores.",
    "targetCustomer": "Independent retailers",
    "region": "India",
    "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
})


def snapshot() -> RunSnapshot:
    return RunSnapshot(
        id="run-assess",
        owner_id="demo-user",
        intake=INTAKE,
        created_at="2026-10-25T00:00:00Z",
        updated_at="2026-10-25T00:00:00Z",
        status=RunStatus.RUNNING,
        market_definition="Local delivery market",
    )


def claim(claim_id: str, text: str, attribute: str = "market_signal", verified: bool = True) -> Claim:
    return Claim(
        id=claim_id,
        stable_key=f"source:{claim_id}",
        text=text,
        subject="Local delivery marketplace",
        attribute=attribute,
        region="India",
        claim_type=ClaimType.SOURCE_REPORTED_FACT,
        source_ids=["source-1"],
        verification_status=VerificationStatus.VERIFIED if verified else VerificationStatus.UNSUPPORTED,
        evidence_grade=EvidenceGrade.C if verified else None,
    )


def evidence(claim_id: str, relation: str = "supports") -> EvidenceRecord:
    return EvidenceRecord(
        id=f"evidence-{claim_id}-{relation}",
        claim_id=claim_id,
        source_id="source-1",
        excerpt="matched excerpt",
        relation=relation,
        excerpt_match="exact",
    )


def by_dimension(artifact):
    items = artifact if isinstance(artifact, list) else artifact.items
    return {item.dimension: item for item in items}


async def test_no_claims_means_every_dimension_is_insufficient() -> None:
    output = await assess_feasibility(snapshot(), [], [], [])

    artifact = output.assessment
    assert artifact is not None
    assert artifact.overall_rating is DimensionRating.INSUFFICIENT_EVIDENCE
    assert all(item.rating is DimensionRating.INSUFFICIENT_EVIDENCE for item in artifact.items)
    assert all(item.data_gaps for item in artifact.items)
    assert "Do not decide" in artifact.recommendation


async def test_only_unverified_claims_are_still_insufficient() -> None:
    claims = [claim("claim-1", "market size grew", verified=False)]
    output = await assess_feasibility(snapshot(), claims, [], [])

    artifact = output.assessment
    assert artifact is not None
    assert artifact.overall_rating is DimensionRating.INSUFFICIENT_EVIDENCE
    assert output.warning is not None
    assert "No verified claims" in output.warning


async def test_supporting_only_dimension_is_favourable() -> None:
    claims = [claim("claim-1", "market size grew 20 percent"), claim("claim-2", "demand rose"), claim("claim-3", "pricing is stable", attribute="pricing")]
    output = await assess_feasibility(snapshot(), claims, [evidence("claim-1"), evidence("claim-2"), evidence("claim-3")], [])

    artifact = output.assessment
    assert artifact is not None
    items = by_dimension(artifact.items)
    assert items["market_size_and_growth"].rating is DimensionRating.FAVOURABLE
    assert items["market_size_and_growth"].supporting_claim_ids == ["claim-1"]
    assert items["market_size_and_growth"].contradicting_claim_ids == []


async def test_contradicting_evidence_produces_mixed_then_unfavourable() -> None:
    size_claim_a = claim("claim-size-a", "market size grew 20 percent")
    size_claim_b = claim("claim-size-b", "market size is expected to grow further")
    contradiction = claim("claim-size-c", "market size declined sharply")

    mixed = by_dimension((await assess_feasibility(
        snapshot(),
        [size_claim_a, size_claim_b, contradiction],
        [evidence("claim-size-a"), evidence("claim-size-b"), evidence("claim-size-c", "contradicts")],
        [],
    )).assessment)
    assert mixed["market_size_and_growth"].rating is DimensionRating.MIXED

    unfavourable = by_dimension((await assess_feasibility(
        snapshot(),
        [size_claim_a, contradiction],
        [evidence("claim-size-a"), evidence("claim-size-c", "contradicts"), evidence("claim-size-c")],
        [],
    )).assessment)
    assert unfavourable["market_size_and_growth"].rating is DimensionRating.UNFAVOURABLE


async def test_evidence_confidence_boundaries() -> None:
    async def confidence_for(total: int, verified_count: int) -> DimensionRating:
        claims = []
        for index in range(total):
            is_verified = index < verified_count
            claims.append(claim(f"claim-{index}", f"demand rose {index}", verified=is_verified))
        records = [evidence(c.id) for c in claims if c.verification_status == VerificationStatus.VERIFIED]
        output = await assess_feasibility(snapshot(), claims, records, [])
        return by_dimension(output.assessment.items)["evidence_confidence"].rating

    # 3 of 3 verified (100%, >=3 claims) -> favourable
    assert await confidence_for(3, 3) is DimensionRating.FAVOURABLE
    # 2 of 4 verified (50%) -> mixed
    assert await confidence_for(4, 2) is DimensionRating.MIXED
    # 1 of 4 verified (25%) -> unfavourable
    assert await confidence_for(4, 1) is DimensionRating.UNFAVOURABLE
    # 2 of 2 verified (100% but fewer than 3 claims) -> mixed, not favourable
    assert await confidence_for(2, 2) is DimensionRating.MIXED


async def test_overall_rating_caps_at_mixed_with_fewer_than_three_scored_dimensions() -> None:
    claims = [claim("claim-1", "demand rose strongly"), claim("claim-2", "demand keeps rising")]
    output = await assess_feasibility(snapshot(), claims, [evidence("claim-1"), evidence("claim-2")], [])

    artifact = output.assessment
    assert artifact is not None
    items = by_dimension(artifact.items)
    assert items["customer_demand"].rating is DimensionRating.FAVOURABLE
    assert artifact.overall_rating is DimensionRating.MIXED
    assert "unproven" in artifact.recommendation


async def test_unfavourable_dimension_drives_overall_and_recommendation() -> None:
    claims = [
        claim("claim-a", "demand rose"),
        claim("claim-b", "adoption is strong"),
        claim("claim-c", "usage is growing"),
        claim("claim-d", "market size declined"),
        claim("claim-e", "market growth stalled"),
    ]
    records = [evidence("claim-a"), evidence("claim-b"), evidence("claim-c"),
               evidence("claim-d", "contradicts"), evidence("claim-e", "contradicts")]
    output = await assess_feasibility(snapshot(), claims, records, [])

    artifact = output.assessment
    assert artifact is not None
    assert artifact.overall_rating in {DimensionRating.MIXED, DimensionRating.UNFAVOURABLE}
    if artifact.overall_rating is DimensionRating.UNFAVOURABLE:
        assert "Pause" in artifact.recommendation or "re-scope" in artifact.recommendation


async def test_observations_do_not_create_ratings_but_are_counted() -> None:
    observations = [CompetitorObservation(competitor_name="Known Co", source_ids=[])]
    output = await assess_feasibility(snapshot(), [], [], observations)

    artifact = output.assessment
    assert artifact is not None
    assert "1 competitor observation" in artifact.summary
    assert artifact.overall_rating is DimensionRating.INSUFFICIENT_EVIDENCE


class ClassificationLLM:
    """Classifies every claim into market_access; keyword mapping would say none."""

    def __init__(self, dimension: str = "market_access") -> None:
        self.dimension = dimension
        self.calls = 0

    async def generate_structured(self, _system: str, _user: str, output_model, **_kwargs):
        self.calls += 1
        assert output_model.__name__ == "ClaimDimensionBatch"
        from app.orchestration.assessment import ClaimDimensionAssignment, ClaimDimensionBatch

        ids = [line.split(" | ")[0] for line in _user.splitlines()]
        return ProviderResponse(
            status="available",
            provider="fake-nvidia",
            value=ClaimDimensionBatch(
                assignments=[ClaimDimensionAssignment(claim_id=claim_id, dimension=self.dimension) for claim_id in ids]
            ),
        )


async def test_llm_classification_maps_claims_beyond_keywords() -> None:
    claims = [
        claim("claim-1", "Sellers struggle with complicated licensing rules"),  # keywords match nothing
        claim("claim-2", "demand rose"),
    ]

    output = await assess_feasibility(snapshot(), claims, [evidence("claim-1"), evidence("claim-2")], [], ClassificationLLM())

    items = by_dimension(output.assessment)
    assert items["market_access"].rating is DimensionRating.FAVOURABLE
    # The model placed both claims in market_access; keyword mapping would have
    # put claim-2 ("demand rose") in customer_demand instead.
    assert items["market_access"].supporting_claim_ids == ["claim-1", "claim-2"]
    assert items["customer_demand"].rating is DimensionRating.INSUFFICIENT_EVIDENCE


async def test_classification_falls_back_to_keywords_on_provider_failure() -> None:
    class BrokenLLM:
        async def generate_structured(self, *_args, **_kwargs):
            raise RuntimeError("provider down")

    claims = [claim("claim-1", "market size grew 20 percent")]

    output = await assess_feasibility(snapshot(), claims, [evidence("claim-1")], [], BrokenLLM())

    items = by_dimension(output.assessment)
    assert items["market_size_and_growth"].rating is DimensionRating.FAVOURABLE


async def test_classification_ignores_unknown_claim_ids() -> None:
    class HallucinatingLLM(ClassificationLLM):
        async def generate_structured(self, _system: str, _user: str, output_model, **_kwargs):
            from app.orchestration.assessment import ClaimDimensionAssignment, ClaimDimensionBatch

            return ProviderResponse(
                status="available",
                provider="fake-nvidia",
                value=ClaimDimensionBatch(assignments=[
                    ClaimDimensionAssignment(claim_id="claim-fabricated", dimension="pricing_viability"),
                    ClaimDimensionAssignment(claim_id="claim-1", dimension="none"),
                ]),
            )

    claims = [claim("claim-1", "market size grew 20 percent")]

    output = await assess_feasibility(snapshot(), claims, [evidence("claim-1")], [], HallucinatingLLM())

    # claim-1 was assigned "none" by the model and not re-keyword-matched (it
    # was in the assignment list); fabricated ids never appear as citations.
    items = by_dimension(output.assessment)
    assert items["pricing_viability"].rating is DimensionRating.INSUFFICIENT_EVIDENCE
    assert all("claim-fabricated" not in item.supporting_claim_ids for item in output.assessment.items)
