"""Deterministic baseline dashboard generation from a terminal research run."""

from __future__ import annotations

from app.dashboards.schemas import (
    ClaimListWidget,
    CompetitorTableWidget,
    DashboardDocument,
    DashboardSection,
    DashboardWidget,
    EvidenceTableWidget,
    GapListWidget,
    MetricCardWidget,
    NoteWidget,
    RatingOverviewWidget,
    VoiceThemesWidget,
)
from app.dashboards.validator import validate_document
from app.research.schemas import ResearchRunDetail
from app.schemas import Claim, EvidenceGrade


_GRADE_RANK = {
    EvidenceGrade.A: 0,
    EvidenceGrade.B: 1,
    EvidenceGrade.C: 2,
    EvidenceGrade.D: 3,
    None: 4,
}
MAX_METRICS = 3
MAX_CLAIMS = 5
MAX_EVIDENCE_CLAIMS = 3


def _usable_claims(run: ResearchRunDetail) -> list[Claim]:
    sources = {source.id for source in run.sources}
    evidence_by_id = {record.id: record for record in run.evidence}
    evidence_by_claim: dict[str, list[str]] = {}
    for record in run.evidence:
        evidence_by_claim.setdefault(record.claim_id, []).append(record.source_id)
    result: list[Claim] = []
    for claim in run.claims:
        if claim.verification_status.value != "verified":
            continue
        source_ids = [
            evidence_by_id[record_id].source_id
            for record_id in claim.evidence_ids
            if record_id in evidence_by_id
        ] + evidence_by_claim.get(claim.id, [])
        if any(source_id in sources for source_id in source_ids):
            result.append(claim)
    return sorted(result, key=lambda item: (_GRADE_RANK.get(item.evidence_grade, 4), item.id))


def default_dashboard_document(run: ResearchRunDetail, *, title: str | None = None) -> DashboardDocument:
    """Build an evidence-first baseline dashboard without inventing any content."""
    product = run.intake.product_name or "Untitled product idea"
    dashboard_title = (title or f"{product} feasibility dashboard").strip()[:160]
    claims = _usable_claims(run)
    metrics = [claim for claim in claims if claim.value is not None and claim.unit][:MAX_METRICS]
    sections: list[DashboardSection] = []

    overview_widgets: list[DashboardWidget] = []
    if run.assessment is not None:
        overview_widgets.append(
            RatingOverviewWidget(
                id="overview-ratings",
                title="Feasibility ratings",
                run_id=run.id,
            )
        )
    overview_widgets.append(
        GapListWidget(
            id="overview-gaps",
            title="Data gaps and warnings",
            run_id=run.id,
        )
    )
    sections.append(
        DashboardSection(
            id="overview",
            title="Feasibility overview",
            widgets=overview_widgets,
        )
    )

    if metrics:
        sections.append(
            DashboardSection(
                id="metrics",
                title="Verified metrics",
                widgets=[
                    MetricCardWidget(
                        id=f"metric-{index}",
                        title=(claim.attribute or claim.subject).replace("_", " ").title()[:120],
                        run_id=run.id,
                        claim_id=claim.id,
                    )
                    for index, claim in enumerate(metrics, start=1)
                ],
            )
        )

    evidence_widgets: list[DashboardWidget] = []
    if claims:
        evidence_widgets.append(
            ClaimListWidget(
                id="verified-claims",
                title="Verified claims",
                run_id=run.id,
                claim_ids=[claim.id for claim in claims[:MAX_CLAIMS]],
            )
        )
        evidence_widgets.append(
            EvidenceTableWidget(
                id="source-excerpts",
                title="Source excerpts",
                run_id=run.id,
                claim_ids=[claim.id for claim in claims[:MAX_EVIDENCE_CLAIMS]],
            )
        )
    else:
        evidence_widgets.append(
            NoteWidget(
                id="no-verified-claims",
                title="Evidence status",
                text="No verified, source-linked claims are available in this run. Only gaps and warnings are shown.",
                attribution="system",
            )
        )
    sections.append(
        DashboardSection(id="evidence", title="Evidence and citations", widgets=evidence_widgets)
    )

    if run.competitor_observations:
        sections.append(
            DashboardSection(
                id="competitors",
                title="Competitor landscape",
                widgets=[
                    CompetitorTableWidget(
                        id="competitor-table",
                        title="Source-linked competitor observations",
                        run_id=run.id,
                    )
                ],
            )
        )
    if run.voice_themes:
        sections.append(
            DashboardSection(
                id="customer-voice",
                title="Customer voice",
                widgets=[
                    VoiceThemesWidget(
                        id="voice-themes",
                        title="Verified mention themes",
                        run_id=run.id,
                    )
                ],
            )
        )

    document = DashboardDocument(title=dashboard_title, sections=sections)
    validate_document(document, {run.id: run}, project_id=run.project_id)
    return document


__all__ = ["default_dashboard_document"]
