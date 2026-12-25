"""Strict contracts for structured dashboards, partial edits and frozen views.

Dashboards are data documents, never executable frontend code. Every data
widget binds to an explicit project-linked research run and verified evidence;
the resolved view is frozen into each immutable dashboard version.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal, Union

from pydantic import Field, field_validator, model_validator

from app.research.comparison import RunComparison
from app.schemas import ApiModel, CompetitorObservation, CustomerVoiceTheme
from app.schemas import DimensionRating, EvidenceGrade, FeasibilityDimension
from app.schemas import ClaimType


class WidgetKind(StrEnum):
    RATING_OVERVIEW = "rating_overview"
    METRIC_CARD = "metric_card"
    CLAIM_LIST = "claim_list"
    EVIDENCE_TABLE = "evidence_table"
    COMPETITOR_TABLE = "competitor_table"
    VOICE_THEMES = "voice_themes"
    GAP_LIST = "gap_list"
    NOTE = "note"
    RUN_COMPARISON = "run_comparison"


class DashboardWidgetBase(ApiModel):
    id: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_-]{1,63}$")
    title: str = Field(min_length=1, max_length=120)

    @field_validator("title", mode="before")
    @classmethod
    def _trim_title(cls, value: Any) -> Any:
        return " ".join(value.split()) if isinstance(value, str) else value


class RunBoundWidget(DashboardWidgetBase):
    run_id: str = Field(min_length=2, max_length=120)


class RatingOverviewWidget(RunBoundWidget):
    kind: Literal[WidgetKind.RATING_OVERVIEW] = WidgetKind.RATING_OVERVIEW
    # Empty means every dimension present in the run's assessment artifact.
    dimensions: list[FeasibilityDimension] = Field(
        default_factory=list, max_length=len(FeasibilityDimension)
    )

    @field_validator("dimensions", mode="before")
    @classmethod
    def _unique_dimensions(cls, value: Any) -> Any:
        if value is None:
            return []
        if not isinstance(value, list):
            return value
        seen: list[FeasibilityDimension] = []
        for item in value:
            if item not in seen:
                seen.append(item)
        return seen


class MetricCardWidget(RunBoundWidget):
    kind: Literal[WidgetKind.METRIC_CARD] = WidgetKind.METRIC_CARD
    claim_id: str = Field(min_length=1, max_length=120)


class ClaimListWidget(RunBoundWidget):
    kind: Literal[WidgetKind.CLAIM_LIST] = WidgetKind.CLAIM_LIST
    claim_ids: list[str] = Field(min_length=1, max_length=8)

    @field_validator("claim_ids", mode="before")
    @classmethod
    def _unique_claims(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        seen: list[str] = []
        for item in value:
            clean = item.strip() if isinstance(item, str) else item
            if clean and clean not in seen:
                seen.append(clean)
        return seen


class EvidenceTableWidget(RunBoundWidget):
    kind: Literal[WidgetKind.EVIDENCE_TABLE] = WidgetKind.EVIDENCE_TABLE
    claim_ids: list[str] = Field(min_length=1, max_length=8)

    @field_validator("claim_ids", mode="before")
    @classmethod
    def _unique_claims(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        seen: list[str] = []
        for item in value:
            clean = item.strip() if isinstance(item, str) else item
            if clean and clean not in seen:
                seen.append(clean)
        return seen


class CompetitorTableWidget(RunBoundWidget):
    kind: Literal[WidgetKind.COMPETITOR_TABLE] = WidgetKind.COMPETITOR_TABLE
    max_rows: int = Field(default=10, ge=1, le=20)


class VoiceThemesWidget(RunBoundWidget):
    kind: Literal[WidgetKind.VOICE_THEMES] = WidgetKind.VOICE_THEMES
    max_rows: int = Field(default=6, ge=1, le=12)


class GapListWidget(RunBoundWidget):
    kind: Literal[WidgetKind.GAP_LIST] = WidgetKind.GAP_LIST


class RunComparisonWidget(RunBoundWidget):
    kind: Literal[WidgetKind.RUN_COMPARISON] = WidgetKind.RUN_COMPARISON
    base_run_id: str = Field(min_length=2, max_length=120)

    @model_validator(mode="after")
    def _distinct_runs(self) -> "RunComparisonWidget":
        if self.base_run_id == self.run_id:
            raise ValueError("base_run_id and run_id must be different runs")
        return self


class NoteWidget(DashboardWidgetBase):
    kind: Literal[WidgetKind.NOTE] = WidgetKind.NOTE
    text: str = Field(min_length=1, max_length=1000)
    attribution: Literal["user", "assistant", "system"] = "user"

    @field_validator("text", mode="before")
    @classmethod
    def _trim_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


DashboardWidget = Annotated[
    Union[
        RatingOverviewWidget,
        MetricCardWidget,
        ClaimListWidget,
        EvidenceTableWidget,
        CompetitorTableWidget,
        VoiceThemesWidget,
        GapListWidget,
        NoteWidget,
        RunComparisonWidget,
    ],
    Field(discriminator="kind"),
]


class DashboardSection(ApiModel):
    id: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_-]{1,63}$")
    title: str = Field(min_length=1, max_length=120)
    widgets: list[DashboardWidget] = Field(min_length=1, max_length=6)

    @field_validator("title", mode="before")
    @classmethod
    def _trim_title(cls, value: Any) -> Any:
        return " ".join(value.split()) if isinstance(value, str) else value


class DashboardDocument(ApiModel):
    title: str = Field(min_length=1, max_length=160)
    sections: list[DashboardSection] = Field(min_length=1, max_length=8)

    @field_validator("title", mode="before")
    @classmethod
    def _trim_title(cls, value: Any) -> Any:
        return " ".join(value.split()) if isinstance(value, str) else value

    @model_validator(mode="after")
    def _validate_unique_ids_and_limits(self) -> "DashboardDocument":
        section_ids: set[str] = set()
        widget_ids: set[str] = set()
        widget_count = 0
        for section in self.sections:
            if section.id in section_ids:
                raise ValueError(f"duplicate section id: {section.id}")
            section_ids.add(section.id)
            for widget in section.widgets:
                if widget.id in widget_ids:
                    raise ValueError(f"duplicate widget id: {widget.id}")
                widget_ids.add(widget.id)
                widget_count += 1
        if widget_count > 24:
            raise ValueError("dashboard cannot contain more than 24 widgets")
        return self


# --- Partial edit operations -------------------------------------------------


class AddSectionOp(ApiModel):
    op: Literal["add_section"] = "add_section"
    section: DashboardSection


class RemoveSectionOp(ApiModel):
    op: Literal["remove_section"] = "remove_section"
    section_id: str = Field(min_length=2, max_length=64)


class ReorderSectionsOp(ApiModel):
    op: Literal["reorder_sections"] = "reorder_sections"
    section_ids: list[str] = Field(min_length=1, max_length=8)


class AddWidgetOp(ApiModel):
    op: Literal["add_widget"] = "add_widget"
    section_id: str = Field(min_length=2, max_length=64)
    widget: DashboardWidget


class RemoveWidgetOp(ApiModel):
    op: Literal["remove_widget"] = "remove_widget"
    section_id: str = Field(min_length=2, max_length=64)
    widget_id: str = Field(min_length=2, max_length=64)


class MoveWidgetOp(ApiModel):
    op: Literal["move_widget"] = "move_widget"
    widget_id: str = Field(min_length=2, max_length=64)
    to_section_id: str = Field(min_length=2, max_length=64)
    before_widget_id: str | None = Field(default=None, max_length=64)


class UpdateWidgetOp(ApiModel):
    op: Literal["update_widget"] = "update_widget"
    section_id: str = Field(min_length=2, max_length=64)
    widget_id: str = Field(min_length=2, max_length=64)
    title: str | None = Field(default=None, min_length=1, max_length=120)
    binding: dict[str, Any] | None = None


class SetTitleOp(ApiModel):
    op: Literal["set_title"] = "set_title"
    title: str = Field(min_length=1, max_length=160)


class RefreshWidgetOp(ApiModel):
    op: Literal["refresh_widget"] = "refresh_widget"
    section_id: str = Field(min_length=2, max_length=64)
    widget_id: str = Field(min_length=2, max_length=64)
    run_id: str | None = Field(default=None, max_length=120)


DashboardEditOp = Annotated[
    Union[
        AddSectionOp,
        RemoveSectionOp,
        ReorderSectionsOp,
        AddWidgetOp,
        RemoveWidgetOp,
        MoveWidgetOp,
        UpdateWidgetOp,
        SetTitleOp,
        RefreshWidgetOp,
    ],
    Field(discriminator="op"),
]


class DashboardEditProposal(ApiModel):
    """Strict structured output accepted from an optional LLM editor."""

    summary: str = Field(default="", max_length=300)
    ops: list[DashboardEditOp] = Field(min_length=1, max_length=12)


class DashboardEditRequest(DashboardEditProposal):
    base_version_number: int | None = Field(default=None, ge=1)


# --- Frozen, resolved presentation data --------------------------------------


class DashboardCitation(ApiModel):
    claim_id: str
    evidence_id: str
    source_id: str
    source_title: str
    publisher: str
    url: str
    excerpt: str
    relation: str
    evidence_grade: EvidenceGrade | None = None


class ResolvedRatingItem(ApiModel):
    dimension: FeasibilityDimension
    rating: DimensionRating
    explanation: str
    data_gaps: list[str] = Field(default_factory=list)
    supporting_claim_ids: list[str] = Field(default_factory=list)
    contradicting_claim_ids: list[str] = Field(default_factory=list)


class ResolvedMetric(ApiModel):
    claim_id: str
    claim_text: str
    claim_type: ClaimType
    value: float
    unit: str
    currency: str | None = None
    year: int | None = None
    period: str | None = None
    region: str | None = None
    evidence_grade: EvidenceGrade | None = None
    citation: DashboardCitation


class ResolvedClaim(ApiModel):
    id: str
    text: str
    claim_type: ClaimType
    evidence_grade: EvidenceGrade | None = None
    value: float | None = None
    unit: str | None = None
    currency: str | None = None
    year: int | None = None
    period: str | None = None
    region: str | None = None
    citations: list[DashboardCitation] = Field(default_factory=list, max_length=3)


class ResolvedEvidenceRow(ApiModel):
    claim_id: str
    claim_text: str
    evidence_grade: EvidenceGrade | None = None
    citation: DashboardCitation


class DashboardViewWidget(ApiModel):
    id: str
    kind: WidgetKind
    title: str
    run_id: str | None = None
    note_text: str | None = None
    attribution: Literal["user", "assistant", "system"] | None = None
    ratings: list[ResolvedRatingItem] = Field(default_factory=list)
    metric: ResolvedMetric | None = None
    claims: list[ResolvedClaim] = Field(default_factory=list)
    evidence: list[ResolvedEvidenceRow] = Field(default_factory=list)
    competitors: list[CompetitorObservation] = Field(default_factory=list)
    themes: list[CustomerVoiceTheme] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    is_partial: bool | None = None
    comparison: RunComparison | None = None

    @model_validator(mode="after")
    def _validate_kind_payload(self) -> "DashboardViewWidget":
        expected: dict[WidgetKind, tuple[str, ...]] = {
            WidgetKind.RATING_OVERVIEW: ("ratings",),
            WidgetKind.METRIC_CARD: ("metric",),
            WidgetKind.CLAIM_LIST: ("claims",),
            WidgetKind.EVIDENCE_TABLE: ("evidence",),
            WidgetKind.COMPETITOR_TABLE: ("competitors",),
            WidgetKind.VOICE_THEMES: ("themes",),
            WidgetKind.GAP_LIST: ("gaps", "warnings", "is_partial"),
            WidgetKind.NOTE: ("note_text", "attribution"),
            WidgetKind.RUN_COMPARISON: ("comparison",),
        }
        for field_name, value in self.model_dump(exclude={"id", "kind", "title", "run_id"}).items():
            if field_name not in expected[self.kind] and value not in (None, [], False):
                raise ValueError(f"field '{field_name}' is not allowed for widget kind '{self.kind.value}'")
        return self


class DashboardViewSection(ApiModel):
    id: str
    title: str
    widgets: list[DashboardViewWidget] = Field(min_length=1, max_length=6)


class DashboardView(ApiModel):
    title: str
    source_run_ids: list[str] = Field(default_factory=list)
    sections: list[DashboardViewSection] = Field(min_length=1, max_length=8)
    resolved_at: datetime


class DashboardVersionSummary(ApiModel):
    version_number: int = Field(ge=1)
    summary: str
    created_at: datetime
    created_by: str
    restored_from_version_number: int | None = None


class DashboardVersion(ApiModel):
    version_number: int = Field(ge=1)
    summary: str
    created_at: datetime
    created_by: str
    restored_from_version_number: int | None = None
    document: DashboardDocument
    view: DashboardView


class DashboardDetail(ApiModel):
    id: str
    project_id: str
    current_version_number: int = Field(ge=1)
    current_version: DashboardVersion
    versions: list[DashboardVersionSummary] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


__all__ = [
    "ClaimListWidget",
    "CompetitorTableWidget",
    "DashboardCitation",
    "DashboardDetail",
    "DashboardDocument",
    "DashboardEditOp",
    "DashboardEditProposal",
    "DashboardEditRequest",
    "DashboardSection",
    "DashboardVersion",
    "DashboardVersionSummary",
    "DashboardView",
    "DashboardViewSection",
    "DashboardViewWidget",
    "DashboardWidget",
    "DashboardWidgetBase",
    "EvidenceTableWidget",
    "GapListWidget",
    "MetricCardWidget",
    "NoteWidget",
    "RatingOverviewWidget",
    "ResolvedClaim",
    "ResolvedEvidenceRow",
    "ResolvedMetric",
    "ResolvedRatingItem",
    "RunComparisonWidget",
    "VoiceThemesWidget",
    "WidgetKind",
]
