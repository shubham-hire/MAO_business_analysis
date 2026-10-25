"""Deterministic feasibility assessment over verified claims only.

Rating rules (documented, not model-decided):

- Each verified claim is mapped to at most one feasibility dimension by keyword
  match on its attribute and text.
- A dimension with no mapped verified claim is rated ``insufficient_evidence``
  and the missing input is recorded as a data gap.
- Otherwise the dimension is rated from its evidence relations: no
  contradicting evidence is ``favourable``, fewer contradicting than supporting
  records is ``mixed``, and equal or more contradicting records is
  ``unfavourable``.
- Evidence confidence is rated from the verified share of all claims instead of
  keywords: at least 0.6 verified and three or more claims is ``favourable``,
  at least 0.3 verified is ``mixed``, anything lower is ``unfavourable``.
- The overall rating averages favourable=1, mixed=0, unfavourable=-1 across
  scored dimensions; at least 0.5 with three or more scored dimensions is
  ``favourable``, above -0.5 is ``mixed``, and anything lower is
  ``unfavourable``. Fewer than three scored dimensions caps the overall rating
  at ``mixed``.

Every non-insufficient item cites the verified claims behind it; the schema
validator rejects uncited items.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.domain.run_snapshot import RunSnapshot
from app.orchestration.stages import StageOutput, utc_now
from app.providers.protocols import LLMProvider
from app.schemas import (
    AssessmentArtifact,
    AssessmentItem,
    Claim,
    CompetitorObservation,
    DimensionRating,
    EvidenceRecord,
    EvidenceGrade,
    FeasibilityDimension,
)

DIMENSION_KEYWORDS: dict[FeasibilityDimension, tuple[str, ...]] = {
    FeasibilityDimension.MARKET_SIZE_AND_GROWTH: (
        "market size", "market growth", "market value", "growth", "cagr",
        "forecast", "billion", "million", "tam",
    ),
    FeasibilityDimension.COMPETITIVE_INTENSITY: (
        "competitor", "competition", "rival", "market share", "incumbent", "player",
    ),
    FeasibilityDimension.PRICING_VIABILITY: (
        "price", "pricing", "cost", "fee", "subscription", "commission", "margin",
    ),
    FeasibilityDimension.CUSTOMER_DEMAND: (
        "demand", "adoption", "willingness", "preference", "usage", "survey", "waitlist",
    ),
    FeasibilityDimension.DIFFERENTIATION_OPPORTUNITY: (
        "feature", "gap", "differentiat", "positioning", "unmet", "niche", "alternative",
    ),
    FeasibilityDimension.MARKET_ACCESS: (
        "availability", "region", "regulatory", "licence", "license", "channel",
        "distribution", "partner", "logistics",
    ),
}

_DIMENSION_ORDER = [
    FeasibilityDimension.MARKET_SIZE_AND_GROWTH,
    FeasibilityDimension.COMPETITIVE_INTENSITY,
    FeasibilityDimension.PRICING_VIABILITY,
    FeasibilityDimension.CUSTOMER_DEMAND,
    FeasibilityDimension.DIFFERENTIATION_OPPORTUNITY,
    FeasibilityDimension.MARKET_ACCESS,
]

_DIMENSION_LABELS: dict[FeasibilityDimension, str] = {
    FeasibilityDimension.MARKET_SIZE_AND_GROWTH: "Market size and growth",
    FeasibilityDimension.COMPETITIVE_INTENSITY: "Competitive intensity",
    FeasibilityDimension.PRICING_VIABILITY: "Pricing viability",
    FeasibilityDimension.CUSTOMER_DEMAND: "Customer demand signals",
    FeasibilityDimension.DIFFERENTIATION_OPPORTUNITY: "Differentiation opportunity",
    FeasibilityDimension.MARKET_ACCESS: "Market access",
    FeasibilityDimension.EVIDENCE_CONFIDENCE: "Evidence confidence",
}

_DATA_GAPS: dict[FeasibilityDimension, str] = {
    FeasibilityDimension.MARKET_SIZE_AND_GROWTH: "No verified market size or growth claims; collect market statistics for the target region.",
    FeasibilityDimension.COMPETITIVE_INTENSITY: "No verified competitor or market-share claims; collect competitor research.",
    FeasibilityDimension.PRICING_VIABILITY: "No verified pricing claims; collect published pricing for comparable offerings.",
    FeasibilityDimension.CUSTOMER_DEMAND: "No verified demand or adoption claims; collect customer voice or adoption data.",
    FeasibilityDimension.DIFFERENTIATION_OPPORTUNITY: "No verified differentiation or gap claims; collect positioning comparisons.",
    FeasibilityDimension.MARKET_ACCESS: "No verified access, channel or regulatory claims; collect regional availability data.",
    FeasibilityDimension.EVIDENCE_CONFIDENCE: "No claims were collected at all; rerun research with an available source provider.",
}

_SCORES = {
    DimensionRating.FAVOURABLE: 1,
    DimensionRating.MIXED: 0,
    DimensionRating.UNFAVOURABLE: -1,
}


class ClaimDimensionAssignment(BaseModel):
    claim_id: str = Field(min_length=1)
    dimension: Literal[
        "market_size_and_growth",
        "competitive_intensity",
        "pricing_viability",
        "customer_demand",
        "differentiation_opportunity",
        "market_access",
        "evidence_confidence",
        "none",
    ]


class ClaimDimensionBatch(BaseModel):
    assignments: list[ClaimDimensionAssignment] = Field(default_factory=list, max_length=100)


async def assess_feasibility(
    run: RunSnapshot,
    claims: list[Claim],
    evidence: list[EvidenceRecord],
    observations: list[CompetitorObservation],
    llm_provider: LLMProvider | None = None,
) -> StageOutput:
    started_at = utc_now()
    product = run.intake.product_name or "The product"
    verified = [claim for claim in claims if claim.verification_status.value == "verified"]
    relation_by_claim: dict[str, list[str]] = {}
    for record in evidence:
        relation_by_claim.setdefault(record.claim_id, []).append(record.relation)

    claims_by_dimension = await classify_claims(verified, llm_provider)

    items: list[AssessmentItem] = []
    for dimension in _DIMENSION_ORDER:
        items.append(_rate_keyword_dimension(dimension, claims_by_dimension.get(dimension, []), relation_by_claim))
    items.append(_rate_evidence_confidence(claims, verified, relation_by_claim))

    overall = _overall_rating([item.rating for item in items])
    scored_count = sum(1 for item in items if item.rating is not DimensionRating.INSUFFICIENT_EVIDENCE)
    gaps = [gap for item in items for gap in item.data_gaps]
    summary = (
        f"Assessment of {product} across seven feasibility dimensions used {len(verified)} verified claims "
        f"from {len(claims)} extracted claims and {len(observations)} competitor "
        f"{'observation' if len(observations) == 1 else 'observations'}. "
        f"{scored_count} of {len(items)} dimensions had verified evidence; the rest are rated "
        f"insufficient evidence."
    )
    recommendation = _recommendation(product, overall, scored_count, gaps)

    artifact = AssessmentArtifact(
        overall_rating=overall,
        summary=summary,
        recommendation=recommendation,
        items=items,
        generated_at=started_at,
    )
    warning = None if verified else "No verified claims were available; every dimension is rated insufficient evidence."
    return StageOutput(
        name="assessment",
        state="completed",
        started_at=started_at,
        completed_at=utc_now(),
        provider="deterministic",
        warning=warning,
        assessment=artifact,
    )


async def classify_claims(
    verified: list[Claim], llm_provider: LLMProvider | None
) -> dict[FeasibilityDimension, list[Claim]]:
    """Map verified claims to dimensions, preferring an LLM classification.

    The model only chooses the mapping; every rating, roll-up and citation
    stays deterministic. On any failure — no provider, request error, unknown
    claim id, schema mismatch — the documented keyword mapping is used, so the
    stage never fails or blocks on a provider.
    """
    claims_by_dimension: dict[FeasibilityDimension, list[Claim]] = {}
    assignments = await _classify_with_llm(verified, llm_provider)
    if assignments is not None:
        known_ids = {claim.id for claim in verified}
        for assignment in assignments:
            if assignment.claim_id in known_ids and assignment.dimension != "none":
                claim = next(c for c in verified if c.id == assignment.claim_id)
                claims_by_dimension.setdefault(FeasibilityDimension(assignment.dimension), []).append(claim)
        # Any claim the model left unassigned falls back to keywords.
        assigned_ids = {a.claim_id for a in assignments}
        for claim in verified:
            if claim.id not in assigned_ids:
                dimension = _dimension_for(claim)
                if dimension is not None:
                    claims_by_dimension.setdefault(dimension, []).append(claim)
    else:
        for claim in verified:
            dimension = _dimension_for(claim)
            if dimension is not None:
                claims_by_dimension.setdefault(dimension, []).append(claim)
    return claims_by_dimension


async def _classify_with_llm(
    verified: list[Claim], llm_provider: LLMProvider | None
) -> list[ClaimDimensionAssignment] | None:
    if llm_provider is None or not verified:
        return None
    system = (
        "Assign each research claim to exactly one feasibility dimension: "
        "market_size_and_growth (market size, value, growth, forecasts), "
        "competitive_intensity (competitors, rivalry, market share), "
        "pricing_viability (prices, costs, fees, margins), "
        "customer_demand (demand, adoption, preferences, behaviour), "
        "differentiation_opportunity (gaps, unmet needs, positioning, features), "
        "market_access (regions, channels, regulation, logistics), "
        "or none when no dimension fits. Judge only from the claim text and attribute."
    )
    user = "\n".join(
        f"{claim.id} | attribute={claim.attribute} | {claim.text[:200]}" for claim in verified[:60]
    )
    try:
        response = await llm_provider.generate_structured(system, user, ClaimDimensionBatch, max_attempts=2)
    except Exception:
        return None
    if response.status != "available" or not isinstance(response.value, ClaimDimensionBatch):
        return None
    return response.value.assignments


def _dimension_for(claim: Claim) -> FeasibilityDimension | None:
    haystack = " ".join(filter(None, [claim.attribute, claim.text])).lower()
    for dimension in _DIMENSION_ORDER:
        if any(keyword in haystack for keyword in DIMENSION_KEYWORDS[dimension]):
            return dimension
    return None


def _rate_keyword_dimension(
    dimension: FeasibilityDimension,
    matched: list[Claim],
    relation_by_claim: dict[str, list[str]],
) -> AssessmentItem:
    if not matched:
        return AssessmentItem(
            dimension=dimension,
            rating=DimensionRating.INSUFFICIENT_EVIDENCE,
            explanation=f"{_DIMENSION_LABELS[dimension]} has no verified claims to rate.",
            data_gaps=[_DATA_GAPS[dimension]],
            confidence_note="No verified claims matched this dimension.",
        )
    supporting: list[str] = []
    contradicting: list[str] = []
    for claim in matched:
        if "contradicts" in relation_by_claim.get(claim.id, []):
            contradicting.append(claim.id)
        else:
            supporting.append(claim.id)
    if not contradicting:
        rating = DimensionRating.FAVOURABLE
        explanation = (
            f"{_DIMENSION_LABELS[dimension]} is favourable: {len(supporting)} verified claim(s) support it and none contradict it."
        )
    elif len(contradicting) < len(supporting):
        rating = DimensionRating.MIXED
        explanation = (
            f"{_DIMENSION_LABELS[dimension]} is mixed: {len(supporting)} supporting and {len(contradicting)} contradicting verified claim(s)."
        )
    else:
        rating = DimensionRating.UNFAVOURABLE
        explanation = (
            f"{_DIMENSION_LABELS[dimension]} is unfavourable: contradicting verified claims ({len(contradicting)}) match or exceed supporting ones ({len(supporting)})."
        )
    grades = sorted({claim.evidence_grade.value for claim in matched if claim.evidence_grade} or {"none"})
    return AssessmentItem(
        dimension=dimension,
        rating=rating,
        explanation=explanation,
        supporting_claim_ids=supporting,
        contradicting_claim_ids=contradicting,
        data_gaps=[],
        confidence_note=f"Based on {len(matched)} verified claim(s); evidence grades: {', '.join(grades)}.",
    )


def _rate_evidence_confidence(
    claims: list[Claim],
    verified: list[Claim],
    relation_by_claim: dict[str, list[str]],
) -> AssessmentItem:
    total = len(claims)
    if total == 0:
        return AssessmentItem(
            dimension=FeasibilityDimension.EVIDENCE_CONFIDENCE,
            rating=DimensionRating.INSUFFICIENT_EVIDENCE,
            explanation="Evidence confidence has no claims to rate.",
            data_gaps=[_DATA_GAPS[FeasibilityDimension.EVIDENCE_CONFIDENCE]],
            confidence_note="No claims were extracted.",
        )
    if not verified:
        # Zero verified claims cannot cite anything, so the schema's citation
        # rule forces an insufficient rating; the data gap records the failure.
        return AssessmentItem(
            dimension=FeasibilityDimension.EVIDENCE_CONFIDENCE,
            rating=DimensionRating.INSUFFICIENT_EVIDENCE,
            explanation=f"Evidence confidence is unresolved: none of {total} extracted claim(s) could be verified against source text.",
            data_gaps=["No extracted claims could be verified against stored source text."],
            confidence_note="Rated from the verified share of extracted claims, not keywords.",
        )
    ratio = len(verified) / total
    if ratio >= 0.6 and len(verified) >= 3:
        rating = DimensionRating.FAVOURABLE
    elif ratio >= 0.3:
        rating = DimensionRating.MIXED
    else:
        rating = DimensionRating.UNFAVOURABLE
    return AssessmentItem(
        dimension=FeasibilityDimension.EVIDENCE_CONFIDENCE,
        rating=rating,
        explanation=(
            f"Evidence confidence is {rating.value}: {len(verified)} of {total} extracted claims were verified against source text "
            f"({ratio:.0%})."
        ),
        supporting_claim_ids=[claim.id for claim in verified],
        contradicting_claim_ids=[
            claim.id for claim in verified if "contradicts" in relation_by_claim.get(claim.id, [])
        ],
        data_gaps=[] if ratio >= 0.3 else ["Most extracted claims could not be verified against stored source text."],
        confidence_note="Rated from the verified share of extracted claims, not keywords.",
    )


def _overall_rating(ratings: list[DimensionRating]) -> DimensionRating:
    scored = [rating for rating in ratings if rating is not DimensionRating.INSUFFICIENT_EVIDENCE]
    if not scored:
        return DimensionRating.INSUFFICIENT_EVIDENCE
    average = sum(_SCORES[rating] for rating in scored) / len(scored)
    if average >= 0.5 and len(scored) >= 3:
        return DimensionRating.FAVOURABLE
    if average > -0.5:
        return DimensionRating.MIXED
    return DimensionRating.UNFAVOURABLE


def _recommendation(product: str, overall: DimensionRating, scored_count: int, gaps: list[str]) -> str:
    gap_text = " ".join(gaps[:3])
    if overall is DimensionRating.INSUFFICIENT_EVIDENCE:
        return (
            f"Do not decide on {product} yet: no dimension had verified evidence. "
            + (f"Next research steps: {gap_text}" if gap_text else "Rerun research with an available source provider.")
        )
    if scored_count < 3:
        return (
            f"Treat the case for {product} as unproven: only {scored_count} dimension(s) had verified evidence, so the overall rating is capped at mixed. "
            + (f"Next research steps: {gap_text}" if gap_text else "")
        ).strip()
    if overall is DimensionRating.FAVOURABLE:
        return f"Proceed to deeper validation of {product}: the scored dimensions lean favourable, but keep the data gaps above under watch."
    if overall is DimensionRating.MIXED:
        return f"Proceed with caution on {product}: evidence is split across dimensions. Close the data gaps before committing."
    return f"Pause and re-scope {product}: verified evidence turns against the concept on at least one dimension."
