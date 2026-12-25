"""Validation and deterministic hydration of dashboard bindings.

Every run-bound widget must reference a terminal run linked to the same
project, and every fact widget must reference verified claims with real source
citations. Hydration produces a frozen `DashboardView` so version rollback
never depends on a run being mutable afterwards.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Mapping

from app.dashboards.schemas import (
    ClaimListWidget,
    CompetitorTableWidget,
    DashboardCitation,
    DashboardDocument,
    DashboardView,
    DashboardViewSection,
    DashboardViewWidget,
    DashboardWidget,
    EvidenceTableWidget,
    GapListWidget,
    MetricCardWidget,
    NoteWidget,
    RatingOverviewWidget,
    ResolvedClaim,
    ResolvedEvidenceRow,
    ResolvedMetric,
    ResolvedRatingItem,
    RunComparisonWidget,
    VoiceThemesWidget,
)
from app.research.comparison import compare_runs
from app.research.schemas import ResearchRunDetail
from app.schemas import Claim, EvidenceGrade, EvidenceRecord, ReportArtifact, RunStatus, SourceSnapshot


TERMINAL_DASHBOARD_STATUSES = frozenset({RunStatus.COMPLETED, RunStatus.PARTIAL})
MAX_CITATIONS_PER_CLAIM = 3
MAX_EVIDENCE_ROWS = 12
MAX_TEXT = 600


class DashboardValidationError(ValueError):
    """The dashboard document or one of its bindings is invalid."""


class DashboardBindingError(DashboardValidationError):
    """A widget references an unavailable, non-terminal or unverified artifact."""


def _bounded(text: str, limit: int = MAX_TEXT) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 1].rstrip() + "…"


def _citation(
    record: EvidenceRecord,
    sources: Mapping[str, SourceSnapshot],
    grade: EvidenceGrade | None,
) -> DashboardCitation | None:
    source = sources.get(record.source_id)
    if source is None:
        return None
    return DashboardCitation(
        claim_id=record.claim_id,
        evidence_id=record.id,
        source_id=source.id,
        source_title=_bounded(source.title, 200),
        publisher=_bounded(source.publisher, 120),
        url=source.url,
        excerpt=_bounded(record.excerpt),
        relation=record.relation,
        evidence_grade=grade,
    )


def _evidence_for_claim(
    claim: Claim,
    evidence_by_id: Mapping[str, EvidenceRecord],
    evidence_by_claim: Mapping[str, list[EvidenceRecord]],
) -> list[EvidenceRecord]:
    records: list[EvidenceRecord] = []
    seen: set[str] = set()
    for record_id in claim.evidence_ids:
        record = evidence_by_id.get(record_id)
        if record is not None and record.id not in seen and record.claim_id == claim.id:
            records.append(record)
            seen.add(record.id)
    for record in evidence_by_claim.get(claim.id, []):
        if record.id not in seen:
            records.append(record)
            seen.add(record.id)
    return records


def _citations_for_claim(
    claim: Claim,
    evidence_by_id: Mapping[str, EvidenceRecord],
    evidence_by_claim: Mapping[str, list[EvidenceRecord]],
    sources: Mapping[str, SourceSnapshot],
) -> list[DashboardCitation]:
    citations: list[DashboardCitation] = []
    for record in _evidence_for_claim(claim, evidence_by_id, evidence_by_claim):
        citation = _citation(record, sources, claim.evidence_grade)
        if citation is not None:
            citations.append(citation)
        if len(citations) >= MAX_CITATIONS_PER_CLAIM:
            break
    return citations


def _require_run(
    widget: DashboardWidget,
    runs: Mapping[str, ResearchRunDetail],
    project_id: str | None,
) -> ResearchRunDetail:
    run_id = getattr(widget, "run_id", None)
    if run_id is None:
        raise DashboardBindingError(f"Widget '{widget.id}' ({widget.kind.value}) must not bind a run.")
    run = runs.get(run_id)
    if run is None:
        raise DashboardBindingError(f"Widget '{widget.id}' references an unavailable run '{run_id}'.")
    if project_id is not None and run.project_id != project_id:
        raise DashboardBindingError(f"Widget '{widget.id}' references a run outside this project.")
    if run.status not in TERMINAL_DASHBOARD_STATUSES:
        raise DashboardBindingError(
            f"Widget '{widget.id}' references run '{run_id}' which has not finished."
        )
    return run


def _claim_maps(run: ResearchRunDetail) -> tuple[
    dict[str, Claim],
    dict[str, EvidenceRecord],
    dict[str, list[EvidenceRecord]],
    dict[str, SourceSnapshot],
]:
    return (
        {claim.id: claim for claim in run.claims},
        {record.id: record for record in run.evidence},
        _group_by(run.evidence, lambda record: record.claim_id),
        {source.id: source for source in run.sources},
    )


def _group_by(items, key) -> dict[str, list]:
    grouped: dict[str, list] = {}
    for item in items:
        grouped.setdefault(key(item), []).append(item)
    return grouped


def _require_verified_claim(
    widget: DashboardWidget,
    claim_id: str,
    claims: Mapping[str, Claim],
) -> Claim:
    claim = claims.get(claim_id)
    if claim is None:
        raise DashboardBindingError(f"Widget '{widget.id}' references unknown claim '{claim_id}'.")
    if claim.verification_status.value != "verified":
        raise DashboardBindingError(
            f"Widget '{widget.id}' references claim '{claim_id}' which is not verified."
        )
    return claim


def _resolve_widget(
    widget: DashboardWidget,
    runs: Mapping[str, ResearchRunDetail],
    project_id: str | None,
) -> DashboardViewWidget:
    common = {"id": widget.id, "kind": widget.kind, "title": widget.title, "run_id": None}
    if isinstance(widget, NoteWidget):
        return DashboardViewWidget(
            **common,
            note_text=widget.text,
            attribution=widget.attribution,
        )

    run = _require_run(widget, runs, project_id)
    common["run_id"] = run.id
    claims, evidence_by_id, evidence_by_claim, sources = _claim_maps(run)

    if isinstance(widget, RatingOverviewWidget):
        if run.assessment is None:
            raise DashboardBindingError(f"Widget '{widget.id}' requires an assessment artifact.")
        items = {item.dimension: item for item in run.assessment.items}
        chosen = (
            list(run.assessment.items)
            if not widget.dimensions
            else [items.get(dimension) for dimension in widget.dimensions]
        )
        selected: list[ResolvedRatingItem] = []
        for item in chosen:
            if item is None:
                dimension = widget.dimensions[len(selected)]
                raise DashboardBindingError(
                    f"Widget '{widget.id}' requests dimension '{dimension.value}' missing from the assessment."
                )
            selected.append(
                ResolvedRatingItem(
                    dimension=item.dimension,
                    rating=item.rating,
                    explanation=_bounded(item.explanation, 1000),
                    data_gaps=list(item.data_gaps),
                    supporting_claim_ids=list(item.supporting_claim_ids),
                    contradicting_claim_ids=list(item.contradicting_claim_ids),
                )
            )
        return DashboardViewWidget(**common, ratings=selected)

    if isinstance(widget, MetricCardWidget):
        claim = _require_verified_claim(widget, widget.claim_id, claims)
        if claim.value is None or not claim.unit:
            raise DashboardBindingError(
                f"Widget '{widget.id}' requires a verified numeric claim; '{claim.id}' has no value/unit."
            )
        citations = _citations_for_claim(claim, evidence_by_id, evidence_by_claim, sources)
        if not citations:
            raise DashboardBindingError(f"Widget '{widget.id}' claim '{claim.id}' has no source citation.")
        return DashboardViewWidget(
            **common,
            metric=ResolvedMetric(
                claim_id=claim.id,
                claim_text=_bounded(claim.text),
                claim_type=claim.claim_type,
                value=claim.value,
                unit=claim.unit,
                currency=claim.currency,
                year=claim.year,
                period=claim.period,
                region=claim.region,
                evidence_grade=claim.evidence_grade,
                citation=citations[0],
            ),
        )

    if isinstance(widget, ClaimListWidget):
        resolved: list[ResolvedClaim] = []
        for claim_id in widget.claim_ids:
            claim = _require_verified_claim(widget, claim_id, claims)
            citations = _citations_for_claim(claim, evidence_by_id, evidence_by_claim, sources)
            if not citations:
                raise DashboardBindingError(f"Widget '{widget.id}' claim '{claim.id}' has no source citation.")
            resolved.append(
                ResolvedClaim(
                    id=claim.id,
                    text=_bounded(claim.text),
                    claim_type=claim.claim_type,
                    evidence_grade=claim.evidence_grade,
                    value=claim.value,
                    unit=claim.unit,
                    currency=claim.currency,
                    year=claim.year,
                    period=claim.period,
                    region=claim.region,
                    citations=citations,
                )
            )
        return DashboardViewWidget(**common, claims=resolved)

    if isinstance(widget, EvidenceTableWidget):
        rows: list[ResolvedEvidenceRow] = []
        for claim_id in widget.claim_ids:
            claim = _require_verified_claim(widget, claim_id, claims)
            records = _evidence_for_claim(claim, evidence_by_id, evidence_by_claim)
            if not records:
                raise DashboardBindingError(f"Widget '{widget.id}' claim '{claim.id}' has no evidence record.")
            for record in records[: max(1, MAX_EVIDENCE_ROWS - len(rows))]:
                citation = _citation(record, sources, claim.evidence_grade)
                if citation is None:
                    continue
                rows.append(
                    ResolvedEvidenceRow(
                        claim_id=claim.id,
                        claim_text=_bounded(claim.text),
                        evidence_grade=claim.evidence_grade,
                        citation=citation,
                    )
                )
                if len(rows) >= MAX_EVIDENCE_ROWS:
                    break
            if len(rows) >= MAX_EVIDENCE_ROWS:
                break
        if not rows:
            raise DashboardBindingError(f"Widget '{widget.id}' has no resolvable evidence rows.")
        return DashboardViewWidget(**common, evidence=rows)

    if isinstance(widget, CompetitorTableWidget):
        return DashboardViewWidget(**common, competitors=list(run.competitor_observations[: widget.max_rows]))

    if isinstance(widget, VoiceThemesWidget):
        return DashboardViewWidget(**common, themes=list(run.voice_themes[: widget.max_rows]))

    if isinstance(widget, RunComparisonWidget):
        base_run = runs.get(widget.base_run_id)
        if base_run is None:
            raise DashboardBindingError(
                f"Widget '{widget.id}' references an unavailable base run '{widget.base_run_id}'."
            )
        if project_id is not None and base_run.project_id != project_id:
            raise DashboardBindingError(f"Widget '{widget.id}' references a base run outside this project.")
        if base_run.status not in TERMINAL_DASHBOARD_STATUSES:
            raise DashboardBindingError(
                f"Widget '{widget.id}' references base run '{widget.base_run_id}' which has not finished."
            )
        diff = compare_runs(project_id or run.project_id, base_run, run)
        return DashboardViewWidget(**common, comparison=diff)

    if isinstance(widget, GapListWidget):
        report: ReportArtifact | None = run.report
        gaps = list(report.data_gaps) if report is not None else []
        warnings: list[str] = []
        for message in ([*(report.warnings if report is not None else []), *(item.message for item in run.warnings)]):
            if message not in warnings:
                warnings.append(message)
        return DashboardViewWidget(
            **common,
            gaps=gaps,
            warnings=warnings,
            is_partial=report.is_partial if report is not None else run.status == RunStatus.PARTIAL,
        )

    raise DashboardValidationError(f"Unsupported widget kind: {widget.kind}")


def validate_document(
    document: DashboardDocument,
    runs: Mapping[str, ResearchRunDetail],
    *,
    project_id: str | None = None,
) -> None:
    """Validate every widget binding without building the frozen view."""
    for section in document.sections:
        for widget in section.widgets:
            _resolve_widget(widget, runs, project_id)


def resolve_dashboard(
    document: DashboardDocument,
    runs: Mapping[str, ResearchRunDetail],
    *,
    project_id: str | None = None,
    resolved_at: datetime | None = None,
) -> DashboardView:
    """Validate and freeze all resolved widget data for one immutable version."""
    sections = [
        DashboardViewSection(
            id=section.id,
            title=section.title,
            widgets=[_resolve_widget(widget, runs, project_id) for widget in section.widgets],
        )
        for section in document.sections
    ]
    source_run_ids = sorted({
        run_id
        for section in sections
        for widget in section.widgets
        for run_id in (
            [widget.run_id] if widget.run_id is not None else []
        ) + (
            [widget.comparison.base_run_id] if widget.comparison is not None else []
        )
    })
    return DashboardView(
        title=document.title,
        source_run_ids=source_run_ids,
        sections=sections,
        resolved_at=resolved_at or datetime.now(timezone.utc),
    )


__all__ = [
    "DashboardBindingError",
    "DashboardValidationError",
    "TERMINAL_DASHBOARD_STATUSES",
    "resolve_dashboard",
    "validate_document",
]
