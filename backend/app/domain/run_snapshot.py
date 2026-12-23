from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from app.schemas import (
    AssessmentArtifact,
    CustomerVoiceTheme,
    MarketDefinitionProposal,
    ProductIntake,
    ReportArtifact,
    RunEvent,
    RunStatus,
    RunWarning,
    Claim,
    CompetitorObservation,
    EvidenceRecord,
    SourceSnapshot,
    StageSnapshot,
)

if TYPE_CHECKING:
    from app.research.schemas import ResearchPlan, ResearchRequest, ResearchTaskState


STAGE_NAMES = (
    "market_statistics",
    "competitor_research",
    "customer_voice",
    "claim_extraction",
    "evidence_verification",
    "assessment",
    "report_generation",
)


@dataclass
class RunSnapshot:
    id: str
    owner_id: str
    intake: ProductIntake
    created_at: datetime
    updated_at: datetime
    status: RunStatus
    market_definition: str
    proposed_market_definition: MarketDefinitionProposal | None = None
    confirmed_market_definition: MarketDefinitionProposal | None = None
    evidence_count: int = 0
    report_available: bool = False
    warnings: list[RunWarning] = field(default_factory=list)
    stages: list[StageSnapshot] = field(default_factory=list)
    events: list[RunEvent] = field(default_factory=list)
    sources: list[SourceSnapshot] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)
    evidence: list[EvidenceRecord] = field(default_factory=list)
    competitor_observations: list[CompetitorObservation] = field(default_factory=list)
    voice_themes: list[CustomerVoiceTheme] = field(default_factory=list)
    assessment: AssessmentArtifact | None = None
    report: ReportArtifact | None = None
    # Milestone 2: optional project-linked research state (backward-compatible defaults)
    project_id: str | None = None
    conversation_id: str | None = None
    research_request: "ResearchRequest | None" = None
    research_plan: "ResearchPlan | None" = None
    research_tasks: list["ResearchTaskState"] = field(default_factory=list)
