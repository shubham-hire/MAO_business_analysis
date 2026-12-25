"""Deterministic FR-16 run comparison for two project-linked research snapshots."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas import (
    ApiModel,
    Claim,
    DimensionRating,
    EvidenceGrade,
    FeasibilityDimension,
    ReportSection,
    RunDetail,
    RunStatus,
    SourceSnapshot,
    VerificationStatus,
)

TERMINAL_STATUSES = {
    RunStatus.COMPLETED,
    RunStatus.PARTIAL,
    RunStatus.FAILED,
}


class SameRunComparisonError(ValueError):
    """Raised when comparing a run snapshot against itself."""


class ClaimDiffItem(ApiModel):
    status: Literal["added", "removed", "changed", "unchanged"]
    match_key: str
    subject: str
    attribute: str
    base_text: str | None = None
    target_text: str | None = None
    base_value: float | None = None
    target_value: float | None = None
    base_unit: str | None = None
    target_unit: str | None = None
    base_currency: str | None = None
    target_currency: str | None = None
    base_year: int | None = None
    target_year: int | None = None
    base_region: str | None = None
    target_region: str | None = None
    base_grade: EvidenceGrade | None = None
    target_grade: EvidenceGrade | None = None
    base_source_url: str | None = None
    target_source_url: str | None = None
    numeric_conflict: bool = False


class DimensionDiffItem(ApiModel):
    dimension: FeasibilityDimension
    base_rating: DimensionRating | None = None
    target_rating: DimensionRating | None = None
    changed: bool
    base_explanation: str | None = None
    target_explanation: str | None = None


class RunComparison(ApiModel):
    project_id: str
    base_run_id: str
    target_run_id: str
    base_status: RunStatus
    target_status: RunStatus
    base_created_at: datetime
    target_created_at: datetime
    base_overall_rating: DimensionRating | None = None
    target_overall_rating: DimensionRating | None = None
    added_claims: list[ClaimDiffItem] = Field(default_factory=list)
    removed_claims: list[ClaimDiffItem] = Field(default_factory=list)
    changed_claims: list[ClaimDiffItem] = Field(default_factory=list)
    unchanged_claim_count: int = 0
    dimension_diffs: list[DimensionDiffItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    summary: str


def _norm(value: str | None) -> str:
    return " ".join((value or "").lower().split())


def _source_url(claim: Claim, sources: dict[str, SourceSnapshot]) -> str | None:
    for source_id in claim.source_ids:
        source = sources.get(source_id)
        if source is not None:
            return source.url
    return None


def _semantic_key(claim: Claim) -> str:
    period = _norm(claim.period) or (str(claim.year) if claim.year is not None else "")
    return f"{_norm(claim.subject)}:{_norm(claim.attribute)}:{_norm(claim.region)}:{period}"


def _verified_claims_by_match_key(detail: RunDetail) -> tuple[dict[str, Claim], dict[str, SourceSnapshot]]:
    sources = {source.id: source for source in detail.sources}
    indexed: dict[str, Claim] = {}
    for claim in detail.claims:
        if claim.verification_status is not VerificationStatus.VERIFIED:
            continue
        # LLM claims embed source_id in stable_key; normalize to semantic key so
        # re-researched facts across different source IDs still match cleanly.
        key = _semantic_key(claim) if claim.stable_key.startswith("source:") else claim.stable_key
        indexed.setdefault(key, claim)
    return indexed, sources


def _claim_changed(base: Claim, target: Claim) -> tuple[bool, bool]:
    numeric_conflict = (
        base.value is not None
        and target.value is not None
        and (
            base.value != target.value
            or _norm(base.unit) != _norm(target.unit)
            or _norm(base.currency) != _norm(target.currency)
        )
    )
    text_changed = _norm(base.text) != _norm(target.text)
    meta_changed = (
        base.evidence_grade != target.evidence_grade
        or base.year != target.year
        or base.value != target.value
        or _norm(base.unit) != _norm(target.unit)
        or _norm(base.currency) != _norm(target.currency)
    )
    return (numeric_conflict or text_changed or meta_changed), numeric_conflict


def _diff_item(
    status: Literal["added", "removed", "changed", "unchanged"],
    match_key: str,
    base: Claim | None,
    target: Claim | None,
    base_sources: dict[str, SourceSnapshot],
    target_sources: dict[str, SourceSnapshot],
    *,
    numeric_conflict: bool = False,
) -> ClaimDiffItem:
    ref = target or base
    assert ref is not None
    return ClaimDiffItem(
        status=status,
        match_key=match_key,
        subject=ref.subject,
        attribute=ref.attribute,
        base_text=base.text if base else None,
        target_text=target.text if target else None,
        base_value=base.value if base else None,
        target_value=target.value if target else None,
        base_unit=base.unit if base else None,
        target_unit=target.unit if target else None,
        base_currency=base.currency if base else None,
        target_currency=target.currency if target else None,
        base_year=base.year if base else None,
        target_year=target.year if target else None,
        base_region=base.region if base else None,
        target_region=target.region if target else None,
        base_grade=base.evidence_grade if base else None,
        target_grade=target.evidence_grade if target else None,
        base_source_url=_source_url(base, base_sources) if base else None,
        target_source_url=_source_url(target, target_sources) if target else None,
        numeric_conflict=numeric_conflict,
    )


def compare_runs(project_id: str, base: RunDetail, target: RunDetail) -> RunComparison:
    """Compare verified claims and feasibility ratings across two owned runs."""
    if base.id == target.id:
        raise SameRunComparisonError("Select two different runs to compare.")

    warnings: list[str] = []
    if base.status not in TERMINAL_STATUSES:
        warnings.append(f"Base run {base.id} is still {base.status.value}; results may be incomplete.")
    elif base.status is RunStatus.PARTIAL or (base.report and base.report.is_partial):
        warnings.append(f"Base run {base.id} is partial; missing stages may appear as removed claims.")
    if target.status not in TERMINAL_STATUSES:
        warnings.append(f"Target run {target.id} is still {target.status.value}; results may be incomplete.")
    elif target.status is RunStatus.PARTIAL or (target.report and target.report.is_partial):
        warnings.append(f"Target run {target.id} is partial; missing stages may appear as removed claims.")

    base_claims, base_sources = _verified_claims_by_match_key(base)
    target_claims, target_sources = _verified_claims_by_match_key(target)

    added: list[ClaimDiffItem] = []
    removed: list[ClaimDiffItem] = []
    changed: list[ClaimDiffItem] = []
    unchanged_count = 0

    all_keys = sorted(set(base_claims) | set(target_claims))
    for key in all_keys:
        left = base_claims.get(key)
        right = target_claims.get(key)
        if left is None and right is not None:
            added.append(_diff_item("added", key, None, right, base_sources, target_sources))
        elif right is None and left is not None:
            removed.append(_diff_item("removed", key, left, None, base_sources, target_sources))
        elif left is not None and right is not None:
            is_changed, conflict = _claim_changed(left, right)
            if is_changed:
                changed.append(
                    _diff_item(
                        "changed", key, left, right, base_sources, target_sources,
                        numeric_conflict=conflict,
                    )
                )
            else:
                unchanged_count += 1

    base_sections: dict[FeasibilityDimension, ReportSection] = (
        {section.dimension: section for section in base.report.sections} if base.report else {}
    )
    target_sections: dict[FeasibilityDimension, ReportSection] = (
        {section.dimension: section for section in target.report.sections} if target.report else {}
    )
    dimension_diffs: list[DimensionDiffItem] = []
    for dimension in FeasibilityDimension:
        left_sec = base_sections.get(dimension)
        right_sec = target_sections.get(dimension)
        if left_sec is None and right_sec is None:
            continue
        left_rating = left_sec.rating if left_sec else None
        right_rating = right_sec.rating if right_sec else None
        dimension_diffs.append(
            DimensionDiffItem(
                dimension=dimension,
                base_rating=left_rating,
                target_rating=right_rating,
                changed=left_rating != right_rating,
                base_explanation=left_sec.explanation if left_sec else None,
                target_explanation=right_sec.explanation if right_sec else None,
            )
        )

    changed_dims = sum(1 for item in dimension_diffs if item.changed)
    summary = (
        f"{len(added)} added, {len(removed)} removed, {len(changed)} changed verified claim(s), "
        f"{unchanged_count} unchanged; {changed_dims} feasibility dimension rating(s) changed."
    )

    return RunComparison(
        project_id=project_id,
        base_run_id=base.id,
        target_run_id=target.id,
        base_status=base.status,
        target_status=target.status,
        base_created_at=base.created_at,
        target_created_at=target.created_at,
        base_overall_rating=base.report.overall_rating if base.report else None,
        target_overall_rating=target.report.overall_rating if target.report else None,
        added_claims=added,
        removed_claims=removed,
        changed_claims=changed,
        unchanged_claim_count=unchanged_count,
        dimension_diffs=dimension_diffs,
        warnings=warnings,
        summary=summary,
    )


__all__ = [
    "ClaimDiffItem",
    "DimensionDiffItem",
    "RunComparison",
    "SameRunComparisonError",
    "compare_runs",
]
