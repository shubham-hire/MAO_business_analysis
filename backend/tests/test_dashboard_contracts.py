"""Unit tests for Milestone 3 dashboard contracts, builder and binding validation."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.dashboards.builder import default_dashboard_document
from app.dashboards.schemas import (
    ClaimListWidget,
    DashboardDocument,
    DashboardEditProposal,
    DashboardSection,
    DashboardViewWidget,
    GapListWidget,
    MetricCardWidget,
    NoteWidget,
    RatingOverviewWidget,
    RunComparisonWidget,
    WidgetKind,
)
from app.dashboards.validator import (
    DashboardBindingError,
    DashboardValidationError,
    resolve_dashboard,
    validate_document,
)
from app.research.schemas import ResearchRunDetail
from app.schemas import (
    AssessmentArtifact,
    AssessmentItem,
    Claim,
    ClaimType,
    CompetitorObservation,
    CustomerVoiceTheme,
    DimensionRating,
    EvidenceGrade,
    EvidenceRecord,
    FeasibilityDimension,
    ReportArtifact,
    ReportCitation,
    ReportSection,
    RunStatus,
    RunWarning,
    SourceSnapshot,
    StageState,
    StageSnapshot,
    VerificationStatus,
    VoiceExcerpt,
)


NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def make_run(*, status: RunStatus = RunStatus.COMPLETED, project_id: str = "proj-1", verified: bool = True) -> ResearchRunDetail:
    source = SourceSnapshot(
        id="src-1",
        title="Regional commerce report",
        url="https://example.org/report",
        publisher="Example Institute",
        retrieval_date=NOW,
        content_hash="hash-1",
        stored_text="The local delivery market in India grew 18% in 2025.",
        provider="offline_fixture",
    )
    claim = Claim(
        id="claim-1",
        stable_key="claim-1",
        text="The local delivery market in India grew 18% in 2025.",
        subject="Local delivery market",
        attribute="market_growth",
        year=2025,
        region="India",
        claim_type=ClaimType.SOURCE_REPORTED_FACT,
        source_ids=["src-1"],
        evidence_ids=["ev-1"],
        verification_status=VerificationStatus.VERIFIED if verified else VerificationStatus.UNSUPPORTED,
        evidence_grade=EvidenceGrade.B if verified else None,
        value=18.0,
        unit="percent",
    )
    evidence = EvidenceRecord(
        id="ev-1",
        claim_id="claim-1",
        source_id="src-1",
        excerpt="The local delivery market in India grew 18% in 2025.",
        relation="supports",
        excerpt_match="exact",
    )
    item = AssessmentItem(
        dimension=FeasibilityDimension.MARKET_SIZE_AND_GROWTH,
        rating=DimensionRating.FAVOURABLE if verified else DimensionRating.INSUFFICIENT_EVIDENCE,
        explanation="Growth is supported by a verified source." if verified else "No verified growth claims.",
        supporting_claim_ids=["claim-1"] if verified else [],
        data_gaps=[] if verified else ["No verified market size claims."],
    )
    assessment = AssessmentArtifact(
        overall_rating=DimensionRating.MIXED,
        summary="One dimension has verified support.",
        recommendation="Collect additional verified evidence before deciding.",
        items=[item],
        generated_at=NOW,
    )
    citation = ReportCitation(
        claim_id="claim-1",
        evidence_id="ev-1",
        source_id="src-1",
        source_title=source.title,
        url=source.url,
        excerpt=evidence.excerpt,
        relation="supports",
        evidence_grade=claim.evidence_grade,
    )
    report = ReportArtifact(
        title="Local delivery feasibility report",
        executive_summary="Partial evidence collected.",
        overall_rating=DimensionRating.MIXED,
        recommendation="Collect additional verified evidence before deciding.",
        market_summary="Local delivery market in India",
        sections=[
            ReportSection(
                dimension=item.dimension,
                rating=item.rating,
                explanation=item.explanation,
                citations=[citation] if verified else [],
                data_gaps=item.data_gaps,
            )
        ],
        voice_themes=[],
        warnings=["Financial modelling is not covered by dedicated agents."],
        data_gaps=item.data_gaps,
        is_partial=not verified,
        generated_at=NOW,
    )
    return ResearchRunDetail(
        id="run-1",
        product_name="Local delivery marketplace",
        region="India",
        market_definition="Local delivery market",
        created_at=NOW,
        updated_at=NOW,
        status=status,
        evidence_count=1 if verified else 0,
        source_count=1,
        claim_count=1,
        verified_claim_count=1 if verified else 0,
        report_available=True,
        warnings=[RunWarning(message="Coverage review incomplete.")],
        stages=[StageSnapshot(name="market_statistics", state=StageState.COMPLETED)],
        intake={
            "productName": "Local delivery marketplace",
            "productDescription": "A delivery marketplace for independent local stores.",
            "targetCustomer": "Independent retailers",
            "region": "India",
            "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
        },
        sources=[source],
        claims=[claim],
        evidence=[evidence],
        competitor_observations=[
            CompetitorObservation(
                competitor_name="Store A",
                source_type="user_listed",
                published_pricing="unknown",
                pricing_status="unknown",
                source_ids=["src-1"],
            )
        ],
        voice_themes=[
            CustomerVoiceTheme(
                theme="Delivery reliability",
                mention_count=3,
                sample_size=4,
                excerpts=[VoiceExcerpt(source_id="src-1", excerpt="Reliable deliveries matter.")],
                source_ids=["src-1"],
                sentiment="positive",
            )
        ],
        assessment=assessment,
        report=report,
        project_id=project_id,
    )


def test_dashboard_schema_enforces_camel_case_uniqueness_and_unknown_fields() -> None:
    document = DashboardDocument.model_validate({
        "title": "  Founder view  ",
        "sections": [
            {
                "id": "overview",
                "title": " Overview ",
                "widgets": [
                    {
                        "id": "gaps",
                        "kind": "gap_list",
                        "title": "Gaps",
                        "runId": "run-1",
                    },
                    {
                        "id": "note",
                        "kind": "note",
                        "title": "Context",
                        "text": " Plain note ",
                        "attribution": "system",
                    },
                ],
            }
        ],
    })
    assert document.title == "Founder view"
    assert document.sections[0].widgets[0].run_id == "run-1"
    assert document.model_dump(by_alias=True)["sections"][0]["widgets"][0]["runId"] == "run-1"

    with pytest.raises(ValidationError):
        DashboardDocument.model_validate({"title": "Bad", "script": "alert(1)"})
    with pytest.raises(ValidationError):
        MetricCardWidget.model_validate({
            "id": "metric", "kind": "custom_html", "title": "Bad", "runId": "run-1", "claimId": "c1"
        })
    with pytest.raises(ValidationError):
        DashboardDocument.model_validate({
            "title": "Duplicate",
            "sections": [
                {"id": "s1", "title": "S1", "widgets": [{"id": "w1", "kind": "note", "title": "N1", "text": "A"}]},
                {"id": "s1", "title": "S2", "widgets": [{"id": "w2", "kind": "note", "title": "N2", "text": "B"}]},
            ],
        })
    with pytest.raises(ValidationError):
        NoteWidget.model_validate({
            "id": "note", "kind": "note", "title": "Note", "text": "Hi", "runId": "run-1"
        })


def test_validator_rejects_non_terminal_foreign_and_unverified_bindings() -> None:
    run = make_run(verified=False)
    metric = MetricCardWidget(id="metric-1", title="Growth", run_id=run.id, claim_id="claim-1")

    with pytest.raises(DashboardBindingError, match="not verified"):
        validate_document(
            DashboardDocument(title="Bad", sections=[DashboardSection(id="s1", title="S1", widgets=[metric])]),
            {run.id: run},
            project_id="proj-1",
        )

    with pytest.raises(DashboardBindingError, match="outside this project"):
        validate_document(
            DashboardDocument(title="Bad", sections=[DashboardSection(id="s1", title="S1", widgets=[metric])]),
            {run.id: run},
            project_id="proj-2",
        )

    pending = make_run(status=RunStatus.RUNNING)
    with pytest.raises(DashboardBindingError, match="has not finished"):
        validate_document(
            DashboardDocument(title="Bad", sections=[DashboardSection(id="s1", title="S1", widgets=[metric])]),
            {pending.id: pending},
            project_id="proj-1",
        )

    unknown = MetricCardWidget(id="metric-2", title="Growth", run_id="run-1", claim_id="missing")
    with pytest.raises(DashboardBindingError, match="unknown claim"):
        validate_document(
            DashboardDocument(title="Bad", sections=[DashboardSection(id="s1", title="S1", widgets=[unknown])]),
            {run.id: run},
            project_id="proj-1",
        )


def test_resolve_dashboard_freezes_verified_citations_and_rejects_mismatched_payload() -> None:
    run = make_run()
    document = default_dashboard_document(run)
    view = resolve_dashboard(document, {run.id: run}, project_id="proj-1")
    assert view.source_run_ids == ["run-1"]
    assert len(view.sections) >= 3
    overview = view.sections[0].widgets
    assert overview[0].kind == WidgetKind.RATING_OVERVIEW
    assert overview[0].ratings[0].dimension.value == "market_size_and_growth"
    assert overview[1].gaps == []
    assert overview[1].warnings

    metric_section = next(section for section in view.sections if section.id == "metrics")
    metric = metric_section.widgets[0].metric
    assert metric is not None
    assert metric.value == 18.0
    assert metric.unit == "percent"
    assert metric.citation.source_title == "Regional commerce report"
    assert metric.citation.url == "https://example.org/report"
    assert metric.citation.relation == "supports"

    evidence_section = next(section for section in view.sections if section.id == "evidence")
    assert evidence_section.widgets[0].claims[0].id == "claim-1"
    assert evidence_section.widgets[1].evidence[0].citation.evidence_id == "ev-1"

    # Frozen view does not change when the underlying run artifacts change.
    run.claims[0].text = "Mutated after resolution"
    assert metric.claim_text == "The local delivery market in India grew 18% in 2025."

    with pytest.raises(ValidationError, match="not allowed"):
        DashboardViewWidget(
            id="bad", kind=WidgetKind.RATING_OVERVIEW, title="Bad", metric=metric
        )


def test_default_builder_is_deterministic_and_honest_without_verified_claims() -> None:
    run = make_run()
    first = default_dashboard_document(run)
    second = default_dashboard_document(run)
    assert first == second
    assert {section.id for section in first.sections} == {
        "overview", "metrics", "evidence", "competitors", "customer-voice"
    }

    sparse = make_run(verified=False)
    document = default_dashboard_document(sparse)
    assert all(section.id != "metrics" for section in document.sections)
    evidence = next(section for section in document.sections if section.id == "evidence")
    assert isinstance(evidence.widgets[0], NoteWidget)
    assert evidence.widgets[0].attribution == "system"
    view = resolve_dashboard(document, {sparse.id: sparse}, project_id="proj-1")
    assert view.sections[0].widgets[0].ratings[0].rating.value == "insufficient_evidence"
    assert view.sections[0].widgets[1].is_partial is True


def test_dashboard_edit_proposal_validates_typed_ops() -> None:
    proposal = DashboardEditProposal.model_validate({
        "summary": "Focus on growth",
        "ops": [
            {"op": "remove_widget", "sectionId": "metrics", "widgetId": "metric-1"},
            {
                "op": "add_widget",
                "sectionId": "evidence",
                "widget": {
                    "id": "claims-2",
                    "kind": "claim_list",
                    "title": "Key claims",
                    "runId": "run-1",
                    "claimIds": ["claim-1", "claim-1"],
                },
            },
        ],
    })
    assert proposal.ops[0].section_id == "metrics"
    assert isinstance(proposal.ops[1].widget, ClaimListWidget)
    assert proposal.ops[1].widget.claim_ids == ["claim-1"]

    with pytest.raises(ValidationError):
        DashboardEditProposal.model_validate({"summary": "Bad", "ops": [{"op": "eval", "code": "..."}]})
    with pytest.raises(ValidationError):
        GapListWidget.model_validate({"id": "g1", "kind": "gap_list", "title": "Gaps", "runId": ""})


def test_validator_rejects_unknown_dimension_and_missing_evidence() -> None:
    run = make_run()
    widget = RatingOverviewWidget(
        id="rating-missing",
        title="Missing dimension",
        run_id=run.id,
        dimensions=[FeasibilityDimension.PRICING_VIABILITY],
    )
    with pytest.raises(DashboardValidationError, match="missing from the assessment"):
        validate_document(
            DashboardDocument(title="Bad", sections=[DashboardSection(id="s1", title="S1", widgets=[widget])]),
            {run.id: run},
            project_id="proj-1",
        )


def test_run_comparison_widget_resolves_and_validates_bindings() -> None:
    with pytest.raises(ValidationError, match="different runs"):
        RunComparisonWidget(id="cmp-same", title="Delta", run_id="run-1", base_run_id="run-1")

    base = make_run(project_id="proj-1")
    target = make_run(project_id="proj-1").model_copy(update={"id": "run-2"})
    widget = RunComparisonWidget(id="cmp-1", title="Snapshot delta", run_id="run-2", base_run_id="run-1")
    doc = DashboardDocument(
        title="Single Dashboard",
        sections=[DashboardSection(id="delta", title="Delta", widgets=[widget])],
    )

    view = resolve_dashboard(doc, {"run-1": base, "run-2": target}, project_id="proj-1")
    assert view.source_run_ids == ["run-1", "run-2"]
    resolved = view.sections[0].widgets[0]
    assert resolved.kind is WidgetKind.RUN_COMPARISON
    assert resolved.comparison is not None
    assert resolved.comparison.base_run_id == "run-1"
    assert resolved.comparison.target_run_id == "run-2"

    foreign_base = make_run(project_id="proj-other")
    with pytest.raises(DashboardBindingError, match="outside this project"):
        validate_document(doc, {"run-1": foreign_base, "run-2": target}, project_id="proj-1")

    running_base = make_run(project_id="proj-1", status=RunStatus.RUNNING)
    with pytest.raises(DashboardBindingError, match="has not finished"):
        validate_document(doc, {"run-1": running_base, "run-2": target}, project_id="proj-1")
