"""Policy validation, versioned persistence and lookup for user-created agents."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

from app.agent_builder.repository import AgentRepository, AgentState
from app.audit.emitter import AuditEmitter
from app.agent_builder.schemas import (
    UserAgentConfig,
    UserAgentCreate,
    UserAgentDetail,
    UserAgentRollbackRequest,
    UserAgentSummary,
    UserAgentVersion,
    UserAgentVersionCreate,
)
from app.research.registry import AgentRegistry
from app.research.schemas import AgentPermission, AgentTemplate
from app.workspace.service import WorkspaceService


class AgentNotFound(Exception):
    pass


class AgentAlreadyExists(Exception):
    pass


class AgentVersionConflict(Exception):
    pass


class AgentPolicyError(Exception):
    """A user agent config exceeds registry permissions or budgets."""


_BUDGET_FIELDS = (
    "max_iterations",
    "max_queries",
    "max_model_calls",
    "max_sources",
    "timeout_seconds",
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def builtin_for_template(template: AgentTemplate, registry: AgentRegistry | None = None):
    registry = registry or AgentRegistry()
    return next((item for item in registry.list() if item.template == template), None)


def required_permissions(template: AgentTemplate, registry: AgentRegistry | None = None) -> list[AgentPermission]:
    """Permissions a user agent must retain to execute its vetted template."""
    builtin = builtin_for_template(template, registry)
    if builtin is None:
        return []
    return [permission for permission in builtin.permissions if permission != AgentPermission.CALL_LLM]


def validate_config(config: UserAgentConfig, registry: AgentRegistry | None = None) -> None:
    registry = registry or AgentRegistry()
    builtin = builtin_for_template(config.template, registry)
    if builtin is None:
        raise AgentPolicyError(f"Template '{config.template.value}' is not registered.")
    if registry.get(config.key) is not None:
        raise AgentPolicyError(f"Agent key '{config.key}' is reserved by a built-in agent.")
    allowed = set(builtin.permissions)
    required = set(required_permissions(builtin.template))
    granted = set(config.permissions)
    if not granted.issubset(allowed):
        raise AgentPolicyError(
            "Permissions exceed the template's allowlist: "
            + ", ".join(sorted(item.value for item in granted - allowed))
        )
    missing = required - granted
    if missing:
        raise AgentPolicyError(
            "Required template permissions cannot be removed: "
            + ", ".join(sorted(item.value for item in missing))
        )
    if config.max_retries > builtin.max_task_retries:
        raise AgentPolicyError(
            f"maxRetries cannot exceed {builtin.max_task_retries} for template '{builtin.template.value}'."
        )
    for field_name in _BUDGET_FIELDS:
        value = getattr(config.max_budget, field_name)
        ceiling = getattr(builtin.max_budget, field_name)
        if value > ceiling:
            raise AgentPolicyError(f"maxBudget.{field_name} exceeds template ceiling {ceiling}.")
        if getattr(config.default_budget, field_name) > value:
            raise AgentPolicyError(f"defaultBudget.{field_name} cannot exceed maxBudget.{field_name}.")


class AgentService(AuditEmitter):
    def __init__(
        self,
        workspace_service: WorkspaceService,
        repository: AgentRepository,
        registry: AgentRegistry | None = None,
    ) -> None:
        self.workspace_service = workspace_service
        self.repository = repository
        self.registry = registry or AgentRegistry()
        self._lock = asyncio.Lock()

    async def _organization_id(self, project_id: str, user_id: str) -> str:
        project = await self.workspace_service.get_project(project_id, user_id)
        return project.organization_id

    @staticmethod
    def _summary(state: AgentState) -> UserAgentSummary:
        current = state.current
        config = current.config
        builtin = builtin_for_template(config.template)
        return UserAgentSummary(
            key=config.key,
            name=config.name,
            description=config.description,
            template=config.template,
            capabilities=list(config.capabilities),
            focus_terms=list(config.focus_terms),
            permissions=list(config.permissions),
            default_budget=config.default_budget,
            max_budget=config.max_budget,
            max_retries=config.max_retries,
            memory_scope=config.memory_scope,
            enabled=config.enabled,
            input_fields=list(builtin.input_fields) if builtin is not None else [],
            output_fields=list(builtin.output_fields) if builtin is not None else [],
            current_version_number=current.version_number,
            version_count=len(state.versions),
            created_at=state.created_at,
            updated_at=state.updated_at,
        )

    @classmethod
    def _detail(cls, state: AgentState) -> UserAgentDetail:
        return UserAgentDetail(
            **cls._summary(state).model_dump(),
            current_version=state.current,
            versions=state.history(),
        )

    async def list_agents(self, project_id: str, user_id: str) -> list[UserAgentSummary]:
        org_id = await self._organization_id(project_id, user_id)
        states = await self.repository.list(org_id)
        return sorted((self._summary(state) for state in states), key=lambda item: item.key)

    async def get_agent(self, project_id: str, user_id: str, key: str) -> UserAgentDetail:
        org_id = await self._organization_id(project_id, user_id)
        state = await self.repository.get(org_id, key)
        if state is None:
            raise AgentNotFound(key)
        return self._detail(state)

    async def get_version(self, project_id: str, user_id: str, key: str, version_number: int) -> UserAgentVersion:
        org_id = await self._organization_id(project_id, user_id)
        state = await self.repository.get(org_id, key)
        if state is None:
            raise AgentNotFound(key)
        for version in state.versions:
            if version.version_number == version_number:
                return version
        raise AgentNotFound(f"{key} version {version_number}")

    async def create_agent(self, project_id: str, user_id: str, payload: UserAgentCreate) -> UserAgentDetail:
        org_id = await self._organization_id(project_id, user_id)
        config = UserAgentConfig.model_validate(payload.model_dump(exclude={"change_summary"}))
        validate_config(config, self.registry)
        async with self._lock:
            if await self.repository.get(org_id, config.key) is not None:
                raise AgentAlreadyExists(config.key)
            timestamp = _now()
            version = UserAgentVersion(
                version_number=1,
                summary=(payload.change_summary or "Initial version.").strip()[:300],
                created_at=timestamp,
                created_by=user_id,
                config=config,
            )
            state = AgentState(
                id=f"agent-{uuid.uuid4().hex[:12]}",
                organization_id=org_id,
                created_at=timestamp,
                updated_at=timestamp,
                versions=[version],
            )
            await self.repository.create(state)
            await self._audit(
                "agent.created", actor_user_id=user_id, target_type="agent",
                target_id=config.key, details={"template": config.template.value, "version": 1},
            )
            return self._detail(state)

    async def create_version(
        self,
        project_id: str,
        user_id: str,
        key: str,
        payload: UserAgentVersionCreate,
    ) -> UserAgentDetail:
        org_id = await self._organization_id(project_id, user_id)
        if payload.config.key != key:
            raise AgentPolicyError("An agent's key is immutable across versions.")
        validate_config(payload.config, self.registry)
        async with self._lock:
            state = await self.repository.get(org_id, key)
            if state is None:
                raise AgentNotFound(key)
            current = state.current
            if payload.base_version_number is not None and payload.base_version_number != current.version_number:
                raise AgentVersionConflict(
                    f"Agent '{key}' changed since version {payload.base_version_number}; current version is {current.version_number}."
                )
            if payload.config == current.config:
                return self._detail(state)
            timestamp = _now()
            version = UserAgentVersion(
                version_number=current.version_number + 1,
                summary=(payload.change_summary or "Agent configuration updated.").strip()[:300],
                created_at=timestamp,
                created_by=user_id,
                config=payload.config,
            )
            state.versions.append(version)
            state.updated_at = timestamp
            await self.repository.save(state)
            await self._audit(
                "agent.versioned", actor_user_id=user_id, target_type="agent",
                target_id=key, details={"version": version.version_number, "summary": version.summary},
            )
            return self._detail(state)

    async def rollback(
        self,
        project_id: str,
        user_id: str,
        key: str,
        payload: UserAgentRollbackRequest,
    ) -> UserAgentDetail:
        org_id = await self._organization_id(project_id, user_id)
        async with self._lock:
            state = await self.repository.get(org_id, key)
            if state is None:
                raise AgentNotFound(key)
            current = state.current
            target = next((item for item in state.versions if item.version_number == payload.version_number), None)
            if target is None:
                raise AgentNotFound(f"{key} version {payload.version_number}")
            if target.version_number == current.version_number:
                return self._detail(state)
            timestamp = _now()
            version = UserAgentVersion(
                version_number=current.version_number + 1,
                summary=(payload.change_summary or f"Restored version {target.version_number}.").strip()[:300],
                created_at=timestamp,
                created_by=user_id,
                restored_from_version_number=target.version_number,
                config=target.config.model_copy(deep=True),
            )
            state.versions.append(version)
            state.updated_at = timestamp
            await self.repository.save(state)
            await self._audit(
                "agent.rolled_back", actor_user_id=user_id, target_type="agent",
                target_id=key, details={"version": version.version_number, "restored_from": payload.version_number},
            )
            return self._detail(state)


__all__ = [
    "AgentAlreadyExists",
    "AgentNotFound",
    "AgentPolicyError",
    "AgentService",
    "AgentVersionConflict",
    "validate_config",
]
