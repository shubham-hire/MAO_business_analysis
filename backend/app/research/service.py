"""Tenant-scoped research service connecting the workspace and run engine."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import ValidationError

from app.domain.run_service import MissingRun, RunService
from app.domain.run_snapshot import RunSnapshot
from app.providers.protocols import LLMProvider, SourceProvider
from app.research.comparison import RunComparison, compare_runs
from app.research.memory import build_research_memory, format_research_memory
from app.research.orchestrator import ResearchOrchestrator
from app.research.planner import propose_plan
from app.research.registry import AgentRegistry
from app.research.schemas import ResearchDraftCreate, ResearchRequest, ResearchRunSummary
from app.schemas import MarketDefinitionProposal, ProductIntake, RunEvent, RunStatus
from app.workspace.schemas import ProductProfile
from app.workspace.service import WorkspaceService


class ResearchProfileIncomplete(Exception):
    """The project profile lacks required fields for a research run."""

    def __init__(self, missing_fields: list[str]) -> None:
        self.missing_fields = missing_fields
        super().__init__(
            "Complete the product profile before starting research: "
            + ", ".join(missing_fields)
            + "."
        )


class ResearchService:
    def __init__(
        self,
        workspace_service: WorkspaceService,
        run_service: RunService,
        *,
        source_provider: SourceProvider | None = None,
        llm_provider: LLMProvider | None = None,
        registry: AgentRegistry | None = None,
        orchestrator: ResearchOrchestrator | None = None,
    ) -> None:
        self.workspace_service = workspace_service
        self.run_service = run_service
        self.source_provider = source_provider
        self.llm_provider = llm_provider
        self.registry = registry or AgentRegistry()
        self.orchestrator = orchestrator or ResearchOrchestrator(
            run_service,
            source_provider=source_provider,
            llm_provider=llm_provider,
            registry=self.registry,
        )

    @staticmethod
    def profile_gaps(profile: ProductProfile) -> list[str]:
        """Return the camelCase fields that must be captured before research."""
        gaps: list[str] = []
        description = profile.product_description.strip()
        if len(description) < 10:
            gaps.append("productDescription")
        if len(profile.target_customer.strip()) < 2:
            gaps.append("targetCustomer")
        if len(profile.region.strip()) < 2:
            gaps.append("region")
        if profile.price_range is None:
            gaps.append("priceRange")
        return gaps

    @classmethod
    def require_intake(cls, profile: ProductProfile) -> ProductIntake:
        gaps = cls.profile_gaps(profile)
        if gaps:
            raise ResearchProfileIncomplete(gaps)
        try:
            return ProductIntake.model_validate({
                "product_name": profile.product_name,
                "product_description": profile.product_description.strip(),
                "target_customer": profile.target_customer.strip(),
                "region": profile.region.strip(),
                "price_range": profile.price_range.model_dump() if profile.price_range else None,
                "competitors": profile.competitors,
                "additional_context": profile.additional_context,
            })
        except ValidationError as error:
            fields = sorted({str(item["loc"][0]) for item in error.errors() if item.get("loc")})
            raise ResearchProfileIncomplete(fields or ["productProfile"]) from error

    def _default_objective(self, project_name: str, profile: ProductProfile) -> str:
        product = profile.product_name or project_name
        region = profile.region.strip() or "the selected region"
        return f"Assess the market feasibility of {product} in {region} using verifiable public evidence."[:2000]

    async def create_draft(
        self,
        project_id: str,
        user_id: str,
        payload: ResearchDraftCreate | None = None,
        *,
        origin: Literal["chat", "workspace"] = "workspace",
    ) -> ResearchRunSummary:
        project = await self.workspace_service.get_project(project_id, user_id)
        conversation_id = payload.conversation_id if payload else None
        if conversation_id is not None:
            await self.workspace_service.get_conversation_detail(project_id, conversation_id, user_id)
        intake = self.require_intake(project.product_profile)
        objective = (payload.objective if payload else None) or self._default_objective(
            project.name, project.product_profile
        )
        request = ResearchRequest(objective=objective[:2000], origin=origin)
        now = datetime.now(timezone.utc)
        placeholder = RunSnapshot(
            id="planning",
            owner_id=user_id,
            intake=intake,
            created_at=now,
            updated_at=now,
            status=RunStatus.DRAFT,
            market_definition="Market definition proposed; confirmation required",
            project_id=project_id,
            conversation_id=conversation_id,
            research_request=request,
        )
        plan = await propose_plan(placeholder, request.objective, self.llm_provider, self.registry)
        return await self.run_service.create_planned_run(
            intake,
            user_id,
            project_id=project_id,
            conversation_id=conversation_id,
            request=request,
            plan=plan,
        )

    async def list_runs(self, project_id: str, user_id: str) -> list[ResearchRunSummary]:
        await self.workspace_service.get_project(project_id, user_id)
        return await self.run_service.list_runs(user_id, project_id)

    async def get_run(self, project_id: str, run_id: str, user_id: str):
        await self.workspace_service.get_project(project_id, user_id)
        return await self.run_service.get_run(run_id, user_id, project_id)

    async def get_report(self, project_id: str, run_id: str, user_id: str):
        await self.workspace_service.get_project(project_id, user_id)
        return await self.run_service.get_report(run_id, user_id, project_id)

    async def compare_runs(
        self, project_id: str, base_run_id: str, target_run_id: str, user_id: str
    ) -> RunComparison:
        await self.workspace_service.get_project(project_id, user_id)
        base = await self.run_service.get_run(base_run_id, user_id, project_id)
        target = await self.run_service.get_run(target_run_id, user_id, project_id)
        return compare_runs(project_id, base, target)

    async def confirm_run(
        self,
        project_id: str,
        run_id: str,
        user_id: str,
        definition: MarketDefinitionProposal | None = None,
    ) -> ResearchRunSummary:
        await self.workspace_service.get_project(project_id, user_id)
        detail = await self.run_service.get_run(run_id, user_id, project_id)
        if definition is None:
            definition = detail.proposed_market_definition or self.run_service._propose_market(detail.intake)
        return await self.run_service.confirm_market_definition(
            run_id, user_id, definition, project_id=project_id
        )

    async def cancel_run(
        self, project_id: str, run_id: str, user_id: str, *, reason: str = "Run cancelled."
    ) -> ResearchRunSummary:
        await self.workspace_service.get_project(project_id, user_id)
        return await self.run_service.cancel_run(
            run_id, user_id, project_id=project_id, reason=reason
        )

    async def retry_run(self, project_id: str, run_id: str, user_id: str) -> ResearchRunSummary:
        await self.workspace_service.get_project(project_id, user_id)
        return await self.run_service.retry_run(run_id, user_id, project_id=project_id)

    async def events(
        self, project_id: str, run_id: str, user_id: str, after: str | None = None
    ) -> list[RunEvent]:
        await self.workspace_service.get_project(project_id, user_id)
        events = await self.run_service.repository.events(run_id, user_id, after)
        if events is None:
            raise MissingRun(run_id)
        return events

    async def execute(self, project_id: str, run_id: str, user_id: str) -> None:
        await self.orchestrator.run(run_id, user_id, project_id=project_id)

    async def research_memory(self, project_id: str, user_id: str) -> str:
        """Render bounded, citation-grounded research memory for chat."""
        await self.workspace_service.get_project(project_id, user_id)
        memory = await build_research_memory(project_id, user_id, self.run_service)
        return format_research_memory(memory)


__all__ = ["ResearchProfileIncomplete", "ResearchService"]
