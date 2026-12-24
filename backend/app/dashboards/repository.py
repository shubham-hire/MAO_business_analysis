"""Tenant-scoped persistence for project dashboards and immutable versions."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol

from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, Text, create_engine, delete, insert, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from app.dashboards.schemas import DashboardVersion, DashboardVersionSummary


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


@dataclass
class DashboardState:
    id: str
    project_id: str
    owner_id: str
    created_at: datetime
    updated_at: datetime
    versions: list[DashboardVersion] = field(default_factory=list)

    @property
    def current(self) -> DashboardVersion:
        return max(self.versions, key=lambda version: version.version_number)

    def history(self) -> list[DashboardVersionSummary]:
        return [
            DashboardVersionSummary(
                version_number=version.version_number,
                summary=version.summary,
                created_at=version.created_at,
                created_by=version.created_by,
                restored_from_version_number=version.restored_from_version_number,
            )
            for version in sorted(self.versions, key=lambda item: item.version_number, reverse=True)
        ]


class DashboardRepository(Protocol):
    async def get(self, project_id: str, owner_id: str) -> DashboardState | None: ...

    async def create(self, state: DashboardState) -> None: ...

    async def save(self, state: DashboardState) -> None: ...


class MemoryDashboardRepository:
    def __init__(self) -> None:
        self._states: dict[str, DashboardState] = {}
        self._lock = asyncio.Lock()

    async def get(self, project_id: str, owner_id: str) -> DashboardState | None:
        async with self._lock:
            state = self._states.get(project_id)
            if state is None or state.owner_id != owner_id:
                return None
            return DashboardState(
                id=state.id,
                project_id=state.project_id,
                owner_id=state.owner_id,
                created_at=state.created_at,
                updated_at=state.updated_at,
                versions=[version.model_copy(deep=True) for version in state.versions],
            )

    async def create(self, state: DashboardState) -> None:
        async with self._lock:
            if state.project_id in self._states:
                raise ValueError(f"dashboard already exists for project {state.project_id}")
            self._states[state.project_id] = self._copy(state)

    async def save(self, state: DashboardState) -> None:
        async with self._lock:
            existing = self._states.get(state.project_id)
            if existing is None or existing.id != state.id or existing.owner_id != state.owner_id:
                raise ValueError("dashboard does not exist")
            self._states[state.project_id] = self._copy(state)

    @staticmethod
    def _copy(state: DashboardState) -> DashboardState:
        return DashboardState(
            id=state.id,
            project_id=state.project_id,
            owner_id=state.owner_id,
            created_at=state.created_at,
            updated_at=state.updated_at,
            versions=[version.model_copy(deep=True) for version in state.versions],
        )


_metadata = MetaData()
_dashboards = Table(
    "dashboards",
    _metadata,
    Column("id", String, primary_key=True),
    Column("project_id", String, nullable=False, unique=True, index=True),
    Column("owner_id", String, nullable=False, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
_dashboard_versions = Table(
    "dashboard_versions",
    _metadata,
    Column("dashboard_id", String, primary_key=True),
    Column("version_number", Integer, primary_key=True),
    Column("payload", Text, nullable=False),
)


class SqlDashboardRepository:
    def __init__(self, database_url: str) -> None:
        if database_url == "memory":
            raise ValueError("SqlDashboardRepository requires a database URL.")
        kwargs: dict = {}
        if database_url.startswith("sqlite"):
            kwargs["poolclass"] = StaticPool
            kwargs["connect_args"] = {"check_same_thread": False}
        self._engine: Engine = create_engine(database_url, **kwargs)
        _metadata.create_all(self._engine)
        self._lock = asyncio.Lock()

    def _load(self, project_id: str, owner_id: str) -> DashboardState | None:
        with self._engine.connect() as connection:
            row = connection.execute(
                select(_dashboards).where(
                    _dashboards.c.project_id == project_id,
                    _dashboards.c.owner_id == owner_id,
                )
            ).first()
            if row is None:
                return None
            version_rows = connection.execute(
                select(_dashboard_versions.c.payload)
                .where(_dashboard_versions.c.dashboard_id == row.id)
                .order_by(_dashboard_versions.c.version_number)
            ).all()
        return DashboardState(
            id=row.id,
            project_id=row.project_id,
            owner_id=row.owner_id,
            created_at=_utc(row.created_at),
            updated_at=_utc(row.updated_at),
            versions=[DashboardVersion.model_validate_json(payload) for (payload,) in version_rows],
        )

    async def get(self, project_id: str, owner_id: str) -> DashboardState | None:
        async with self._lock:
            return self._load(project_id, owner_id)

    async def create(self, state: DashboardState) -> None:
        async with self._lock:
            with self._engine.begin() as connection:
                connection.execute(_dashboards.insert().values(
                    id=state.id,
                    project_id=state.project_id,
                    owner_id=state.owner_id,
                    created_at=state.created_at,
                    updated_at=state.updated_at,
                ))
                self._insert_versions(connection, state)

    async def save(self, state: DashboardState) -> None:
        async with self._lock:
            with self._engine.begin() as connection:
                result = connection.execute(
                    update(_dashboards)
                    .where(
                        _dashboards.c.id == state.id,
                        _dashboards.c.project_id == state.project_id,
                        _dashboards.c.owner_id == state.owner_id,
                    )
                    .values(updated_at=state.updated_at)
                )
                if result.rowcount != 1:
                    raise ValueError("dashboard does not exist")
                connection.execute(
                    delete(_dashboard_versions).where(_dashboard_versions.c.dashboard_id == state.id)
                )
                self._insert_versions(connection, state)

    @staticmethod
    def _insert_versions(connection, state: DashboardState) -> None:
        for version in state.versions:
            connection.execute(_dashboard_versions.insert().values(
                dashboard_id=state.id,
                version_number=version.version_number,
                payload=json.dumps(version.model_dump(mode="json")),
            ))


__all__ = ["DashboardRepository", "DashboardState", "MemoryDashboardRepository", "SqlDashboardRepository"]
