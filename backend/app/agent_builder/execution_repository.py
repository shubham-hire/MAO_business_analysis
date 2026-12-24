"""Tenant-scoped persistence for sandboxed agent executions and history."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from sqlalchemy import Column, DateTime, MetaData, String, Table, Text, create_engine, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from app.agent_builder.execution_schemas import (
    AgentExecutionDetail,
    AgentExecutionEvent,
    AgentExecutionInput,
    AgentExecutionResult,
    AgentExecutionStatus,
)


@dataclass
class AgentExecutionState:
    id: str
    project_id: str
    owner_id: str
    agent_key: str
    agent_version_number: int
    template: str
    status: AgentExecutionStatus
    created_at: datetime
    updated_at: datetime
    input: AgentExecutionInput
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    warning: str | None = None
    events: list[AgentExecutionEvent] = field(default_factory=list)
    result: AgentExecutionResult | None = None

    def detail(self) -> AgentExecutionDetail:
        return AgentExecutionDetail(
            id=self.id,
            project_id=self.project_id,
            agent_key=self.agent_key,
            agent_version_number=self.agent_version_number,
            template=self.template,
            status=self.status,
            created_at=self.created_at,
            updated_at=self.updated_at,
            started_at=self.started_at,
            completed_at=self.completed_at,
            error_code=self.error_code,
            warning=self.warning,
            input=self.input,
            events=list(self.events),
            result=self.result,
        )


class AgentExecutionRepository(Protocol):
    async def get(self, execution_id: str, owner_id: str, project_id: str | None = None) -> AgentExecutionState | None: ...

    async def list(self, project_id: str, owner_id: str) -> list[AgentExecutionState]: ...

    async def create(self, state: AgentExecutionState) -> None: ...

    async def save(self, state: AgentExecutionState) -> None: ...


class MemoryAgentExecutionRepository:
    def __init__(self) -> None:
        self._states: dict[str, AgentExecutionState] = {}
        self._lock = asyncio.Lock()

    async def get(self, execution_id: str, owner_id: str, project_id: str | None = None) -> AgentExecutionState | None:
        async with self._lock:
            state = self._states.get(execution_id)
            if state is None or state.owner_id != owner_id:
                return None
            if project_id is not None and state.project_id != project_id:
                return None
            return self._copy(state)

    async def list(self, project_id: str, owner_id: str) -> list[AgentExecutionState]:
        async with self._lock:
            return [
                self._copy(state)
                for state in self._states.values()
                if state.project_id == project_id and state.owner_id == owner_id
            ]

    async def create(self, state: AgentExecutionState) -> None:
        async with self._lock:
            self._states[state.id] = self._copy(state)

    async def save(self, state: AgentExecutionState) -> None:
        async with self._lock:
            existing = self._states.get(state.id)
            if existing is None or existing.owner_id != state.owner_id:
                raise ValueError("agent execution does not exist")
            self._states[state.id] = self._copy(state)

    @staticmethod
    def _copy(state: AgentExecutionState) -> AgentExecutionState:
        return AgentExecutionState(
            id=state.id,
            project_id=state.project_id,
            owner_id=state.owner_id,
            agent_key=state.agent_key,
            agent_version_number=state.agent_version_number,
            template=state.template,
            status=state.status,
            created_at=state.created_at,
            updated_at=state.updated_at,
            input=state.input.model_copy(deep=True),
            started_at=state.started_at,
            completed_at=state.completed_at,
            error_code=state.error_code,
            warning=state.warning,
            events=[event.model_copy(deep=True) for event in state.events],
            result=state.result.model_copy(deep=True) if state.result is not None else None,
        )


_metadata = MetaData()
_executions = Table(
    "agent_executions",
    _metadata,
    Column("id", String, primary_key=True),
    Column("project_id", String, nullable=False, index=True),
    Column("owner_id", String, nullable=False, index=True),
    Column("agent_key", String, nullable=False),
    Column("status", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("payload", Text, nullable=False),
)


class SqlAgentExecutionRepository:
    def __init__(self, database_url: str) -> None:
        if database_url == "memory":
            raise ValueError("SqlAgentExecutionRepository requires a database URL.")
        kwargs: dict = {}
        if database_url.startswith("sqlite"):
            kwargs["poolclass"] = StaticPool
            kwargs["connect_args"] = {"check_same_thread": False}
        self._engine: Engine = create_engine(database_url, **kwargs)
        _metadata.create_all(self._engine)
        self._lock = asyncio.Lock()

    @staticmethod
    def _dump(state: AgentExecutionState) -> str:
        return json.dumps({
            "id": state.id,
            "project_id": state.project_id,
            "owner_id": state.owner_id,
            "agent_key": state.agent_key,
            "agent_version_number": state.agent_version_number,
            "template": state.template,
            "status": state.status.value,
            "created_at": state.created_at.isoformat(),
            "updated_at": state.updated_at.isoformat(),
            "started_at": state.started_at.isoformat() if state.started_at else None,
            "completed_at": state.completed_at.isoformat() if state.completed_at else None,
            "error_code": state.error_code,
            "warning": state.warning,
            "input": state.input.model_dump(mode="json"),
            "events": [event.model_dump(mode="json") for event in state.events],
            "result": state.result.model_dump(mode="json") if state.result else None,
        })

    @staticmethod
    def _load(payload: str) -> AgentExecutionState:
        data = json.loads(payload)
        return AgentExecutionState(
            id=data["id"],
            project_id=data["project_id"],
            owner_id=data["owner_id"],
            agent_key=data["agent_key"],
            agent_version_number=data["agent_version_number"],
            template=data["template"],
            status=AgentExecutionStatus(data["status"]),
            created_at=datetime.fromisoformat(data["created_at"]),
            updated_at=datetime.fromisoformat(data["updated_at"]),
            started_at=datetime.fromisoformat(data["started_at"]) if data["started_at"] else None,
            completed_at=datetime.fromisoformat(data["completed_at"]) if data["completed_at"] else None,
            error_code=data["error_code"],
            warning=data["warning"],
            input=AgentExecutionInput.model_validate(data["input"]),
            events=[AgentExecutionEvent.model_validate(item) for item in data["events"]],
            result=AgentExecutionResult.model_validate(data["result"]) if data["result"] else None,
        )

    def _select(self, clause) -> list[AgentExecutionState]:
        with self._engine.connect() as connection:
            rows = connection.execute(select(_executions.c.payload).where(clause)).all()
        return [self._load(row[0]) for row in rows]

    async def get(self, execution_id: str, owner_id: str, project_id: str | None = None) -> AgentExecutionState | None:
        async with self._lock:
            states = self._select(_executions.c.id == execution_id)
            state = next((item for item in states if item.owner_id == owner_id), None)
            if state is None or (project_id is not None and state.project_id != project_id):
                return None
            return state

    async def list(self, project_id: str, owner_id: str) -> list[AgentExecutionState]:
        async with self._lock:
            states = self._select(
                (_executions.c.project_id == project_id) & (_executions.c.owner_id == owner_id)
            )
            return sorted(states, key=lambda item: item.updated_at, reverse=True)

    async def create(self, state: AgentExecutionState) -> None:
        async with self._lock:
            with self._engine.begin() as connection:
                connection.execute(_executions.insert().values(
                    id=state.id,
                    project_id=state.project_id,
                    owner_id=state.owner_id,
                    agent_key=state.agent_key,
                    status=state.status.value,
                    created_at=state.created_at,
                    updated_at=state.updated_at,
                    payload=self._dump(state),
                ))

    async def save(self, state: AgentExecutionState) -> None:
        async with self._lock:
            with self._engine.begin() as connection:
                result = connection.execute(
                    update(_executions)
                    .where(_executions.c.id == state.id, _executions.c.owner_id == state.owner_id)
                    .values(
                        status=state.status.value,
                        updated_at=state.updated_at,
                        payload=self._dump(state),
                    )
                )
                if result.rowcount != 1:
                    raise ValueError("agent execution does not exist")


__all__ = [
    "AgentExecutionRepository",
    "AgentExecutionState",
    "MemoryAgentExecutionRepository",
    "SqlAgentExecutionRepository",
]
