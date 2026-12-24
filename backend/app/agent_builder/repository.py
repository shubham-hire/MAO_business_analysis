"""Tenant-scoped persistence for persistent user agents and immutable versions."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol

from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, Text, create_engine, delete, insert, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from app.agent_builder.schemas import UserAgentVersion, UserAgentVersionSummary


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


@dataclass
class AgentState:
    id: str
    organization_id: str
    created_at: datetime
    updated_at: datetime
    versions: list[UserAgentVersion] = field(default_factory=list)

    @property
    def key(self) -> str:
        return self.current.config.key

    @property
    def current(self) -> UserAgentVersion:
        return max(self.versions, key=lambda version: version.version_number)

    def history(self) -> list[UserAgentVersionSummary]:
        return [
            UserAgentVersionSummary(
                version_number=version.version_number,
                summary=version.summary,
                created_at=version.created_at,
                created_by=version.created_by,
                restored_from_version_number=version.restored_from_version_number,
            )
            for version in sorted(self.versions, key=lambda item: item.version_number, reverse=True)
        ]


class AgentRepository(Protocol):
    async def get(self, organization_id: str, key: str) -> AgentState | None: ...

    async def list(self, organization_id: str) -> list[AgentState]: ...

    async def create(self, state: AgentState) -> None: ...

    async def save(self, state: AgentState) -> None: ...


class MemoryAgentRepository:
    def __init__(self) -> None:
        self._by_org: dict[str, dict[str, AgentState]] = {}
        self._lock = asyncio.Lock()

    async def get(self, organization_id: str, key: str) -> AgentState | None:
        async with self._lock:
            state = self._by_org.get(organization_id, {}).get(key)
            return self._copy(state) if state is not None else None

    async def list(self, organization_id: str) -> list[AgentState]:
        async with self._lock:
            return [self._copy(state) for state in self._by_org.get(organization_id, {}).values()]

    async def create(self, state: AgentState) -> None:
        async with self._lock:
            agents = self._by_org.setdefault(state.organization_id, {})
            if state.key in agents:
                raise ValueError(f"agent '{state.key}' already exists")
            agents[state.key] = self._copy(state)

    async def save(self, state: AgentState) -> None:
        async with self._lock:
            agents = self._by_org.get(state.organization_id, {})
            existing = agents.get(state.key)
            if existing is None or existing.id != state.id:
                raise ValueError("agent does not exist")
            agents[state.key] = self._copy(state)

    @staticmethod
    def _copy(state: AgentState) -> AgentState:
        return AgentState(
            id=state.id,
            organization_id=state.organization_id,
            created_at=state.created_at,
            updated_at=state.updated_at,
            versions=[version.model_copy(deep=True) for version in state.versions],
        )


_metadata = MetaData()
_agents = Table(
    "user_agents",
    _metadata,
    Column("id", String, primary_key=True),
    Column("organization_id", String, nullable=False, index=True),
    Column("key", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
_agent_versions = Table(
    "user_agent_versions",
    _metadata,
    Column("agent_id", String, primary_key=True),
    Column("version_number", Integer, primary_key=True),
    Column("payload", Text, nullable=False),
)


class SqlAgentRepository:
    def __init__(self, database_url: str) -> None:
        if database_url == "memory":
            raise ValueError("SqlAgentRepository requires a database URL.")
        kwargs: dict = {}
        if database_url.startswith("sqlite"):
            kwargs["poolclass"] = StaticPool
            kwargs["connect_args"] = {"check_same_thread": False}
        self._engine: Engine = create_engine(database_url, **kwargs)
        _metadata.create_all(self._engine)
        self._lock = asyncio.Lock()

    def _load(self, organization_id: str, key: str) -> AgentState | None:
        with self._engine.connect() as connection:
            row = connection.execute(
                select(_agents).where(
                    _agents.c.organization_id == organization_id,
                    _agents.c.key == key,
                )
            ).first()
            if row is None:
                return None
            version_rows = connection.execute(
                select(_agent_versions.c.payload)
                .where(_agent_versions.c.agent_id == row.id)
                .order_by(_agent_versions.c.version_number)
            ).all()
        return AgentState(
            id=row.id,
            organization_id=row.organization_id,
            created_at=_utc(row.created_at),
            updated_at=_utc(row.updated_at),
            versions=[UserAgentVersion.model_validate_json(payload) for (payload,) in version_rows],
        )

    async def get(self, organization_id: str, key: str) -> AgentState | None:
        async with self._lock:
            return self._load(organization_id, key)

    async def list(self, organization_id: str) -> list[AgentState]:
        async with self._lock:
            with self._engine.connect() as connection:
                rows = connection.execute(
                    select(_agents.c.key).where(_agents.c.organization_id == organization_id)
                ).all()
            return [state for (key,) in rows if (state := self._load(organization_id, key)) is not None]

    async def create(self, state: AgentState) -> None:
        async with self._lock:
            with self._engine.begin() as connection:
                connection.execute(_agents.insert().values(
                    id=state.id,
                    organization_id=state.organization_id,
                    key=state.key,
                    created_at=state.created_at,
                    updated_at=state.updated_at,
                ))
                self._insert_versions(connection, state)

    async def save(self, state: AgentState) -> None:
        async with self._lock:
            with self._engine.begin() as connection:
                result = connection.execute(
                    update(_agents)
                    .where(
                        _agents.c.id == state.id,
                        _agents.c.organization_id == state.organization_id,
                        _agents.c.key == state.key,
                    )
                    .values(updated_at=state.updated_at)
                )
                if result.rowcount != 1:
                    raise ValueError("agent does not exist")
                connection.execute(
                    delete(_agent_versions).where(_agent_versions.c.agent_id == state.id)
                )
                self._insert_versions(connection, state)

    @staticmethod
    def _insert_versions(connection, state: AgentState) -> None:
        for version in state.versions:
            connection.execute(_agent_versions.insert().values(
                agent_id=state.id,
                version_number=version.version_number,
                payload=json.dumps(version.model_dump(mode="json")),
            ))


__all__ = ["AgentRepository", "AgentState", "MemoryAgentRepository", "SqlAgentRepository"]
