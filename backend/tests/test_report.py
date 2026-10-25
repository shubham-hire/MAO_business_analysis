"""Unit tests for deterministic report assembly."""

from __future__ import annotations

from app.orchestration.report import generate_report
from app.orchestration.stages import StageOutput
from app.schemas import (
    AssessmentArtifact,
    AssessmentItem,
    Claim,
    ClaimType,
    DimensionRating,
    EvidenceGrade,
    EvidenceRecord,
    FeasibilityDimension,
    ProductIntake,
    RunStatus,
    SourceSnapshot,
    VerificationStatus,
)
from datetime import datetime, timezone


INTAKE = ProductIntake.model_validate({
    "productName": "Local delivery marketplace",
    "productDescription": "A delivery marketplace for independent local stores.",
    "targetCustomer": "Independent retailers",
    "region": "India",
    "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
})


def source(source_id: str = "source-1") -> SourceSnapshot:
    return SourceSnapshot(
        id=source_id,
        title="Market note",
        url="https://example.com/market",
        publisher="Example Press",
        retrieval_date=datetime.now(timezone.utc),
        content_hash="hash",
        stored_text="Independent retailers reported repeat delivery demand.",
        provider="offline",
    )


def claim(claim_id: str, verified: bool = True) -> Claim:
    return Claim(
        id=claim_id,
        stable_key=f"source:{claim_id}",
        text="Independent retailers reported repeat delivery demand.",
        subject="Local delivery marketplace",
        attribute="demand_signal",
        region="India",
        claim_type=ClaimType.SOURCE_REPORTED_FACT,
        source_ids=["source-1"],
        verification_status=VerificationStatus.VERIFIED if verified else VerificationStatus.UNSUPPORTED,
        evidence_grade=EvidenceGrade.C if verified else None,
    )


def evidence(claim_id: str, relation: str = "supports") -> EvidenceRecord:
    return EvidenceRecord(
        id=f"evidence-{claim_id}",
        claim_id=claim_id,
        source_id="source-1",
        excerpt="Independent retailers reported repeat delivery demand.",
        relation=relation,
        excerpt_match="exact",
    )


def assessment() -> AssessmentArtifact:
    return AssessmentArtifact(
        overall_rating=DimensionRating.MIXED,
        summary="Assessment summary text.",
        recommendation="Proceed with caution.",
        items=[
            AssessmentItem(
                dimension=FeasibilityDimension.CUSTOMER_DEMAND,
                rating=DimensionRating.FAVOURABLE,
                explanation="One supporting verified claim.",
                supporting_claim_ids=["claim-1"],
            ),
            AssessmentItem(
                dimension=FeasibilityDimension.COMPETITIVE_INTENSITY,
                rating=DimensionRating.INSUFFICIENT_EVIDENCE,
                explanation="No verified claims.",
                data_gaps=["Collect competitor research."],
            ),
        ],
        generated_at=datetime.now(timezone.utc),
    )


def test_citations_only_come_from_verified_claims_and_known_sources() -> None:
    output = generate_report(
        "Local delivery marketplace",
        "Local delivery market",
        assessment(),
        claims=[claim("claim-1", verified=True), claim("claim-ghost", verified=True)],
        evidence=[evidence("claim-1"), evidence("claim-ghost")],
        sources=[source()],
        observations=[],
        warnings=[],
        prior_stages=[],
    )

    artifact = output.report
    assert artifact is not None
    demand = next(section for section in artifact.sections if section.dimension is FeasibilityDimension.CUSTOMER_DEMAND)
    assert len(demand.citations) == 1
    citation = demand.citations[0]
    assert citation.claim_id == "claim-1"
    assert citation.url == "https://example.com/market"
    assert citation.evidence_grade is EvidenceGrade.C
    # The unverified claim produces no citations anywhere in the report.
    assert all(c.claim_id != "claim-ghost" for section in artifact.sections for c in section.citations)


def test_partial_flag_reflects_warnings_and_stage_states() -> None:
    base_args = dict(
        product_name="Local delivery marketplace",
        market_definition="Local delivery market",
        assessment=assessment(),
        claims=[claim("claim-1")],
        evidence=[evidence("claim-1")],
        sources=[source()],
        observations=[],
    )
    clean = generate_report(prior_stages=[StageOutput(name="market_statistics", state="completed")], warnings=[], **base_args)
    warned = generate_report(prior_stages=[StageOutput(name="market_statistics", state="completed")], warnings=["A provider failed."], **base_args)
    partial_stage = generate_report(prior_stages=[StageOutput(name="competitor_research", state="partial")], warnings=[], **base_args)

    assert clean.report.is_partial is False
    assert warned.report.is_partial is True
    assert partial_stage.report.is_partial is True
    assert warned.report.warnings == ["A provider failed."]


def test_voice_notes_appear_only_when_appropriate() -> None:
    base_args = dict(
        product_name="Local delivery marketplace",
        market_definition="Local delivery market",
        assessment=assessment(),
        claims=[claim("claim-1")],
        evidence=[evidence("claim-1")],
        sources=[source()],
        observations=[],
        warnings=[],
        prior_stages=[],
    )
    with_themes = generate_report(voice_themes=[], **base_args)  # explicit empty: refusal note
    from app.schemas import CustomerVoiceTheme

    themes = [CustomerVoiceTheme(theme="pricing concerns", mention_count=2, sample_size=3)]
    with_data = generate_report(voice_themes=themes, **base_args)
    omitted = generate_report(**base_args)  # parameter omitted entirely

    assert "No customer-voice themes met the minimum sample size." in with_themes.report.executive_summary
    assert "pricing concerns (2/3)" in with_data.report.executive_summary
    assert with_data.report.voice_themes[0].theme == "pricing concerns"
    assert "customer-voice" not in omitted.report.executive_summary.lower()


def test_report_shape_and_disclaimer() -> None:
    output = generate_report(
        "Local delivery marketplace",
        "Local delivery market",
        assessment(),
        claims=[claim("claim-1")],
        evidence=[evidence("claim-1")],
        sources=[source()],
        observations=[],
        warnings=[],
        prior_stages=[],
    )

    artifact = output.report
    assert output.name == "report_generation"
    assert output.state == "completed"
    assert artifact.title == "Local delivery marketplace market feasibility report"
    assert artifact.overall_rating is DimensionRating.MIXED
    assert artifact.recommendation == "Proceed with caution."
    assert artifact.market_summary == "Local delivery market"
    assert "decision support" in artifact.disclaimer
    assert artifact.data_gaps == ["Collect competitor research."]
