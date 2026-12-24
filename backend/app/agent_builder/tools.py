"""Vetted tool registry and fail-closed permission wrappers for user agents.

The registry is declarative and fixed: agents cannot register tools, upload
code, open shells or reach arbitrary network endpoints. Only the seven reviewed
research templates and these permission-scoped provider proxies are callable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import Field

from app.domain.run_snapshot import RunSnapshot
from app.providers.protocols import LLMProvider, ProviderResponse, SourceProvider
from app.research.schemas import AgentPermission
from app.schemas import ApiModel, SourceSnapshot


class ToolSpec(ApiModel):
    name: str = Field(min_length=2, max_length=64)
    permission: AgentPermission
    description: str = Field(min_length=1, max_length=500)
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    sandboxed: bool = True


TOOL_REGISTRY: dict[AgentPermission, ToolSpec] = {
    AgentPermission.SEARCH_SOURCES: ToolSpec(
        name="search_sources",
        permission=AgentPermission.SEARCH_SOURCES,
        description="Query the configured source provider within the agent's query and source budget.",
        input_schema={"type": "object", "properties": {"run": "RunSnapshot", "stage": "string"}},
        output_schema={"type": "object", "properties": {"sources": "array<SourceSnapshot>"}},
    ),
    AgentPermission.CALL_LLM: ToolSpec(
        name="call_llm",
        permission=AgentPermission.CALL_LLM,
        description="Call the configured hosted model with structured Pydantic output validation.",
        input_schema={"type": "object", "properties": {"system_prompt": "string", "user_content": "string"}},
        output_schema={"type": "object", "properties": {"value": "BaseModel"}},
    ),
    AgentPermission.READ_SOURCES: ToolSpec(
        name="read_sources",
        permission=AgentPermission.READ_SOURCES,
        description="Read retained source snapshots from the current task or input research run.",
        input_schema={"type": "object", "properties": {"source_ids": "array<string>"}},
        output_schema={"type": "object", "properties": {"sources": "array<SourceSnapshot>"}},
    ),
    AgentPermission.READ_CLAIMS: ToolSpec(
        name="read_claims",
        permission=AgentPermission.READ_CLAIMS,
        description="Read verified claims and evidence records linked to the input research run.",
        input_schema={"type": "object", "properties": {"claim_ids": "array<string>"}},
        output_schema={"type": "object", "properties": {"claims": "array<Claim>"}},
    ),
    AgentPermission.WRITE_ARTIFACTS: ToolSpec(
        name="write_artifacts",
        permission=AgentPermission.WRITE_ARTIFACTS,
        description="Persist typed execution artifacts (sources, claims, themes, assessment, report).",
        input_schema={"type": "object", "properties": {"artifact": "TypedArtifact"}},
        output_schema={"type": "object", "properties": {"execution_id": "string"}},
    ),
}


@dataclass
class ToolAudit:
    calls: dict[str, int] = field(default_factory=dict)
    denied: list[str] = field(default_factory=list)

    def record(self, tool: AgentPermission | str, *, denied: bool = False) -> None:
        name = tool.value if isinstance(tool, AgentPermission) else tool
        if denied:
            message = f"{name}: permission denied"
            if message not in self.denied:
                self.denied.append(message)
            return
        self.calls[name] = self.calls.get(name, 0) + 1


class PermissionDeniedError(PermissionError):
    """Raised when a tool is invoked without the agent's permission."""


class PermittedSourceProvider:
    """Fail-closed proxy enforcing the SEARCH_SOURCES permission."""

    def __init__(
        self,
        delegate: SourceProvider,
        permissions: set[AgentPermission],
        audit: ToolAudit,
    ) -> None:
        object.__setattr__(self, "_delegate", delegate)
        object.__setattr__(self, "_allowed", AgentPermission.SEARCH_SOURCES in permissions)
        object.__setattr__(self, "_audit", audit)

    def _require(self) -> None:
        if not self._allowed:
            self._audit.record(AgentPermission.SEARCH_SOURCES, denied=True)
            raise PermissionDeniedError("search_sources permission is disabled")

    async def collect(self, run: RunSnapshot, stage: str) -> ProviderResponse[list[SourceSnapshot]]:
        self._require()
        self._audit.record(AgentPermission.SEARCH_SOURCES)
        return await self._delegate.collect(run, stage)

    def __getattr__(self, name: str) -> Any:
        delegate = object.__getattribute__(self, "_delegate")
        attr = getattr(delegate, name)
        if name == "collect_queries" and callable(attr):
            audit = object.__getattribute__(self, "_audit")
            allowed = object.__getattribute__(self, "_allowed")

            async def guarded(*args: Any, **kwargs: Any) -> Any:
                if not allowed:
                    audit.record(AgentPermission.SEARCH_SOURCES, denied=True)
                    raise PermissionDeniedError("search_sources permission is disabled")
                audit.record(AgentPermission.SEARCH_SOURCES)
                return await attr(*args, **kwargs)

            return guarded
        return attr


class PermittedLLMProvider:
    """Fail-closed proxy enforcing the CALL_LLM permission."""

    def __init__(
        self,
        delegate: LLMProvider | None,
        permissions: set[AgentPermission],
        audit: ToolAudit,
    ) -> None:
        self.delegate = delegate
        self.allowed = AgentPermission.CALL_LLM in permissions
        self.audit = audit

    async def generate_structured(
        self,
        system_prompt: str,
        user_content: str,
        output_model: type,
        *,
        max_attempts: int | None = None,
    ) -> ProviderResponse:
        if not self.allowed:
            self.audit.record(AgentPermission.CALL_LLM, denied=True)
            return ProviderResponse(
                status="unavailable",
                provider="permission_denied",
                value=None,
                warning="call_llm permission is disabled for this agent.",
                error_code="permission_denied",
                attempts=0,
            )
        if self.delegate is None:
            return ProviderResponse(
                status="unavailable",
                provider="deterministic",
                value=None,
                warning="No hosted model is configured; deterministic execution was used.",
                error_code="llm_unavailable",
                attempts=0,
            )
        self.audit.record(AgentPermission.CALL_LLM)
        return await self.delegate.generate_structured(
            system_prompt, user_content, output_model, max_attempts=max_attempts
        )


__all__ = [
    "TOOL_REGISTRY",
    "PermissionDeniedError",
    "PermittedLLMProvider",
    "PermittedSourceProvider",
    "ToolAudit",
    "ToolSpec",
]
