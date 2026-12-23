from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class RunStatus(StrEnum):
    DRAFT = "draft"
    AWAITING_MARKET_CONFIRMATION = "awaiting_market_confirmation"
    QUEUED = "queued"
    RUNNING = "running"
    PARTIAL = "partial"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StageState(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    SKIPPED = "skipped"


class ClaimType(StrEnum):
    SOURCE_REPORTED_FACT = "source_reported_fact"
    CALCULATION = "calculation"
    INFERENCE = "inference"
    HYPOTHESIS = "hypothesis"


class VerificationStatus(StrEnum):
    VERIFIED = "verified"
    UNSUPPORTED = "unsupported"
    UNCHECKED = "unchecked"


class EvidenceGrade(StrEnum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"


class PriceRange(ApiModel):
    minimum: float = Field(ge=0)
    maximum: float = Field(ge=0)
    currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")

    @model_validator(mode="after")
    def validate_order(self) -> "PriceRange":
        if self.minimum > self.maximum:
            raise ValueError("minimum price cannot exceed maximum price")
        return self


class ProductIntake(ApiModel):
    product_name: str | None = Field(default=None, max_length=160)
    product_description: str = Field(min_length=10, max_length=5000)
    target_customer: str = Field(min_length=2, max_length=500)
    region: str = Field(min_length=2, max_length=160)
    price_range: PriceRange
    competitors: list[str] = Field(default_factory=list, max_length=20)
    additional_context: str | None = Field(default=None, max_length=3000)

    @field_validator("product_description", "target_customer", "region", mode="before")
    @classmethod
    def trim_required_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip()
        return value

    @field_validator("competitors", mode="before")
    @classmethod
    def normalize_competitors(cls, value: Any) -> Any:
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError("competitors must be a list")
        return [item.strip() for item in value if isinstance(item, str) and item.strip()]


class MarketDefinitionProposal(ApiModel):
    category: str = Field(min_length=2, max_length=300)
    included_boundaries: str = Field(min_length=2, max_length=2000)
    excluded_boundaries: str = Field(default="", max_length=2000)
    competitors: list[str] = Field(default_factory=list, max_length=20)
    competitor_reasons: dict[str, str] = Field(default_factory=dict)

    @field_validator("category", "included_boundaries", "excluded_boundaries", mode="before")
    @classmethod
    def trim_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("competitors", mode="before")
    @classmethod
    def normalize_names(cls, value: Any) -> Any:
        if value is None:
            return []
        return [item.strip() for item in value if isinstance(item, str) and item.strip()]


class RunWarning(ApiModel):
    stage: str | None = None
    source: str | None = None
    message: str


class SourceSnapshot(ApiModel):
    id: str
    title: str
    url: str
    publisher: str
    publication_date: datetime | None = None
    retrieval_date: datetime
    content_hash: str
    stored_text: str | None = None
    permitted_excerpt: str | None = None
    origin: str = "provider"
    provider: str


class EvidenceRecord(ApiModel):
    id: str
    claim_id: str
    source_id: str
    excerpt: str = Field(min_length=1)
    start_offset: int | None = Field(default=None, ge=0)
    end_offset: int | None = Field(default=None, ge=0)
    relation: str = Field(pattern=r"^(supports|contradicts)$")
    excerpt_match: str = Field(pattern=r"^(exact|fuzzy|missing)$")


class Claim(ApiModel):
    id: str
    stable_key: str
    text: str
    subject: str
    attribute: str
    period: str | None = None
    year: int | None = Field(default=None, ge=1900, le=2200)
    region: str | None = None
    claim_type: ClaimType
    source_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    independence_group: str | None = None
    verification_status: VerificationStatus = VerificationStatus.UNCHECKED
    evidence_grade: EvidenceGrade | None = None
    value: float | None = None
    unit: str | None = None
    currency: str | None = None

    @model_validator(mode="after")
    def validate_numeric_context(self) -> "Claim":
        if self.value is not None and (not self.unit or (self.year is None and not self.period) or not self.region):
            raise ValueError("numeric claims require unit, year or period, and region")
        return self


class CoverageSnapshot(ApiModel):
    summary: str = ""
    covered_dimensions: list[str] = Field(default_factory=list)
    missing_dimensions: list[str] = Field(default_factory=list)


class DimensionRating(StrEnum):
    FAVOURABLE = "favourable"
    MIXED = "mixed"
    UNFAVOURABLE = "unfavourable"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class FeasibilityDimension(StrEnum):
    MARKET_SIZE_AND_GROWTH = "market_size_and_growth"
    COMPETITIVE_INTENSITY = "competitive_intensity"
    PRICING_VIABILITY = "pricing_viability"
    CUSTOMER_DEMAND = "customer_demand"
    DIFFERENTIATION_OPPORTUNITY = "differentiation_opportunity"
    MARKET_ACCESS = "market_access"
    EVIDENCE_CONFIDENCE = "evidence_confidence"


class AssessmentItem(ApiModel):
    """A rating for one feasibility dimension over verified claims only."""

    dimension: FeasibilityDimension
    rating: DimensionRating
    explanation: str = Field(min_length=1, max_length=2000)
    supporting_claim_ids: list[str] = Field(default_factory=list)
    contradicting_claim_ids: list[str] = Field(default_factory=list)
    data_gaps: list[str] = Field(default_factory=list, max_length=10)
    confidence_note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def require_citations(self) -> "AssessmentItem":
        if self.rating is not DimensionRating.INSUFFICIENT_EVIDENCE:
            if not self.supporting_claim_ids and not self.contradicting_claim_ids:
                raise ValueError("assessment items must cite at least one verified claim")
        return self


class AssessmentArtifact(ApiModel):
    overall_rating: DimensionRating
    summary: str = Field(min_length=1, max_length=4000)
    recommendation: str = Field(min_length=1, max_length=2000)
    items: list[AssessmentItem] = Field(min_length=1)
    generated_at: datetime


class ReportCitation(ApiModel):
    """A verified claim plus the source excerpt that backs it."""

    claim_id: str
    evidence_id: str
    source_id: str
    source_title: str
    url: str
    excerpt: str
    relation: str = Field(pattern=r"^(supports|contradicts)$")
    evidence_grade: EvidenceGrade | None = None


class ReportSection(ApiModel):
    dimension: FeasibilityDimension
    rating: DimensionRating
    explanation: str
    citations: list[ReportCitation] = Field(default_factory=list)
    data_gaps: list[str] = Field(default_factory=list)


class ReportArtifact(ApiModel):
    title: str
    executive_summary: str
    overall_rating: DimensionRating
    recommendation: str
    market_summary: str
    sections: list[ReportSection] = Field(min_length=1)
    voice_themes: list[CustomerVoiceTheme] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    data_gaps: list[str] = Field(default_factory=list)
    is_partial: bool
    disclaimer: str = (
        "This report covers market feasibility only. It is decision support, not a decision, "
        "and every rating links to verifiable source evidence."
    )
    generated_at: datetime


class VoiceExcerpt(ApiModel):
    source_id: str
    excerpt: str = Field(min_length=1, max_length=2000)


class CustomerVoiceTheme(ApiModel):
    """A customer-voice theme with honest sample accounting.

    `sample_size` is the number of voice sources reviewed; `mention_count` is
    the number of distinct sources whose stored text verifiably contains one of
    the theme's excerpts. The mention count is computed deterministically, never
    taken from a model.
    """

    theme: str = Field(min_length=1, max_length=300)
    summary: str = Field(default="", max_length=1000)
    mention_count: int = Field(default=0, ge=0)
    sample_size: int = Field(default=0, ge=0)
    excerpts: list[VoiceExcerpt] = Field(default_factory=list, max_length=20)
    source_ids: list[str] = Field(default_factory=list, max_length=20)
    sentiment: Literal["positive", "negative", "mixed", "unknown"] = "unknown"


class CompetitorObservation(ApiModel):
    """Source-linked competitor facts retained before deterministic verification."""

    competitor_name: str = Field(min_length=1, max_length=240)
    source_type: Literal["user_listed", "discovered"] = "discovered"
    identity: str = Field(default="unknown", max_length=1000)
    target_customer: str = Field(default="unknown", max_length=1000)
    features: list[str] = Field(default_factory=list, max_length=20)
    positioning: str = Field(default="unknown", max_length=1000)
    published_pricing: str = Field(default="unknown", max_length=300)
    pricing_status: Literal["published", "unknown", "not_found"] = "unknown"
    billing_period: str = Field(default="unknown", max_length=120)
    currency: str = Field(default="unknown", max_length=20)
    regional_availability: str = Field(default="unknown", max_length=500)
    source_ids: list[str] = Field(default_factory=list, max_length=20)
    verification_status: VerificationStatus = VerificationStatus.UNCHECKED

    @property
    def name(self) -> str:
        return self.competitor_name

    @property
    def origin(self) -> str:
        return self.source_type

    @property
    def source_kind(self) -> str:
        return self.source_type

    @property
    def is_user_listed(self) -> bool:
        return self.source_type == "user_listed"

    @property
    def pricing(self) -> str:
        return self.published_pricing


class StageResult(ApiModel):
    name: str
    state: StageState
    attempt: int = Field(default=1, ge=1)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    provider: str | None = None
    source_ids: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    source_count: int = Field(default=0, ge=0)
    claim_count: int = Field(default=0, ge=0)
    evidence_count: int = Field(default=0, ge=0)
    warning: str | None = None
    error_code: str | None = None
    iterations: int = Field(default=0, ge=0)
    query_count: int = Field(default=0, ge=0)
    model_call_count: int = Field(default=0, ge=0)
    usage: dict[str, int | float] = Field(default_factory=dict)
    coverage: CoverageSnapshot | None = None
    budget_exhausted: bool = False
    observations: list[CompetitorObservation] = Field(default_factory=list)


# Backwards-compatible name for the first control-plane implementation.
StageSnapshot = StageResult


class RunEvent(ApiModel):
    id: str
    run_id: str
    type: str
    timestamp: datetime
    message: str
    status: str
    actor: str = "system"
    stage: str | None = None
    iteration: int | None = Field(default=None, ge=1)
    query_count: int | None = Field(default=None, ge=0)
    model_call_count: int | None = Field(default=None, ge=0)
    source_count: int | None = Field(default=None, ge=0)
    budget_exhausted: bool | None = None
    coverage: CoverageSnapshot | None = None
    task_id: str | None = Field(default=None, max_length=64)
    agent_key: str | None = Field(default=None, max_length=64)


class RunSummary(ApiModel):
    id: str
    product_name: str
    region: str
    market_definition: str
    created_at: datetime
    updated_at: datetime
    status: RunStatus
    evidence_count: int = Field(ge=0)
    source_count: int = Field(default=0, ge=0)
    claim_count: int = Field(default=0, ge=0)
    verified_claim_count: int = Field(default=0, ge=0)
    report_available: bool
    warnings: list[RunWarning] = Field(default_factory=list)
    proposed_market_definition: MarketDefinitionProposal | None = None
    confirmed_market_definition: MarketDefinitionProposal | None = None


class RunDetail(RunSummary):
    stages: list[StageResult]
    intake: ProductIntake
    sources: list[SourceSnapshot] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    competitor_observations: list[CompetitorObservation] = Field(default_factory=list)
    voice_themes: list[CustomerVoiceTheme] = Field(default_factory=list)
    assessment: AssessmentArtifact | None = None
    report: ReportArtifact | None = None


class EventPage(ApiModel):
    events: list[RunEvent]


class RefinementRequest(ApiModel):
    message: str = Field(min_length=1, max_length=2000)

    @field_validator("message")
    @classmethod
    def _require_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Refinement message must not be blank.")
        return cleaned


class ErrorBody(ApiModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(ApiModel):
    error: ErrorBody
