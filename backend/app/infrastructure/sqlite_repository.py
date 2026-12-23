from __future__ import annotations

import asyncio
import json
from datetime import datetime

from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, select
from sqlalchemy.pool import StaticPool

from app.domain.run_snapshot import RunSnapshot
from app.research.schemas import ResearchPlan, ResearchRequest, ResearchTaskState
from app.schemas import (
    AssessmentArtifact,
    Claim,
    CompetitorObservation,
    CustomerVoiceTheme,
    EvidenceRecord,
    MarketDefinitionProposal,
    ProductIntake,
    ReportArtifact,
    RunEvent,
    RunStatus,
    RunWarning,
    SourceSnapshot,
    StageSnapshot,
)

_runs_table = Table(
    "runs",
    MetaData(),
    Column("id", String, primary_key=True),
    Column("owner_id", String, nullable=False, index=True),
    Column("snapshot", String, nullable=False),
)
_events_table = Table(
    "events",
    _runs_table.metadata,
    # seq is the surrogate primary key: SQLite only autoincrements an integer PK.
    Column("seq", Integer, primary_key=True, autoincrement=True),
    Column("id", String, nullable=False, index=True),
    Column("run_id", String, nullable=False, index=True),
    Column("payload", String, nullable=False),
)


def _dump_model(value) -> dict | None:
    return value.model_dump(mode="json") if value is not None else None


def dump_run(run: RunSnapshot) -> str:
    """Serialize a snapshot to JSON, preserving field names for round-tripping."""
    return json.dumps({
        "id": run.id,
        "owner_id": run.owner_id,
        "intake": run.intake.model_dump(mode="json"),
        "created_at": run.created_at.isoformat(),
        "updated_at": run.updated_at.isoformat(),
        "status": run.status.value,
        "market_definition": run.market_definition,
        "proposed_market_definition": _dump_model(run.proposed_market_definition),
        "confirmed_market_definition": _dump_model(run.confirmed_market_definition),
        "evidence_count": run.evidence_count,
        "report_available": run.report_available,
        "warnings": [warning.model_dump(mode="json") for warning in run.warnings],
        "stages": [stage.model_dump(mode="json") for stage in run.stages],
        "events": [event.model_dump(mode="json") for event in run.events],
        "sources": [source.model_dump(mode="json") for source in run.sources],
        "claims": [claim.model_dump(mode="json") for claim in run.claims],
        "evidence": [record.model_dump(mode="json") for record in run.evidence],
        "competitor_observations": [observation.model_dump(mode="json") for observation in run.competitor_observations],
        "voice_themes": [theme.model_dump(mode="json") for theme in run.voice_themes],
        "assessment": _dump_model(run.assessment),
        "report": _dump_model(run.report),
        "project_id": run.project_id,
        "conversation_id": run.conversation_id,
        "research_request": _dump_model(run.research_request),
        "research_plan": _dump_model(run.research_plan),
        "research_tasks": [task.model_dump(mode="json") for task in run.research_tasks],
    })


def load_run(payload: str) -> RunSnapshot:
    data = json.loads(payload)
    return RunSnapshot(
        id=data["id"],
        owner_id=data["owner_id"],
        intake=ProductIntake.model_validate(data["intake"]),
        created_at=datetime.fromisoformat(data["created_at"]),
        updated_at=datetime.fromisoformat(data["updated_at"]),
        status=RunStatus(data["status"]),
        market_definition=data["market_definition"],
        proposed_market_definition=MarketDefinitionProposal.model_validate(data["proposed_market_definition"]) if data["proposed_market_definition"] else None,
        confirmed_market_definition=MarketDefinitionProposal.model_validate(data["confirmed_market_definition"]) if data["confirmed_market_definition"] else None,
        evidence_count=data["evidence_count"],
        report_available=data["report_available"],
        warnings=[RunWarning.model_validate(item) for item in data["warnings"]],
        stages=[StageSnapshot.model_validate(item) for item in data["stages"]],
        events=[RunEvent.model_validate(item) for item in data["events"]],
        sources=[SourceSnapshot.model_validate(item) for item in data["sources"]],
        claims=[Claim.model_validate(item) for item in data["claims"]],
        evidence=[EvidenceRecord.model_validate(item) for item in data["evidence"]],
        competitor_observations=[CompetitorObservation.model_validate(item) for item in data["competitor_observations"]],
        voice_themes=[CustomerVoiceTheme.model_validate(item) for item in data["voice_themes"]],
        assessment=AssessmentArtifact.model_validate(data["assessment"]) if data.get("assessment") else None,
        report=ReportArtifact.model_validate(data["report"]) if data.get("report") else None,
        project_id=data.get("project_id"),
        conversation_id=data.get("conversation_id"),
        research_request=ResearchRequest.model_validate(data["research_request"]) if data.get("research_request") else None,
        research_plan=ResearchPlan.model_validate(data["research_plan"]) if data.get("research_plan") else None,
        research_tasks=[ResearchTaskState.model_validate(item) for item in data.get("research_tasks", [])],
    )


class SqliteRunRepository:
    """SQLAlchemy-backed RunRepository.

    The run snapshot is stored as one JSON row and events live in their own
    table so the `after` cursor stays indexed. Intended for local development
    with SQLite; the same schema maps to PostgreSQL later.
    """

    def __init__(self, database_url: str) -> None:
        kwargs: dict = {}
        if database_url.startswith("sqlite"):
            # A shared single connection keeps :memory: databases alive across calls.
            kwargs["poolclass"] = StaticPool
            kwargs["connect_args"] = {"check_same_thread": False}
        self._engine = create_engine(database_url, **kwargs)
        _runs_table.metadata.create_all(self._engine)
        self._lock = asyncio.Lock()

    async def create(self, run: RunSnapshot) -> None:
        async with self._lock:
            with self._engine.begin() as connection:
                connection.execute(_runs_table.insert().values(
                    id=run.id, owner_id=run.owner_id, snapshot=dump_run(run),
                ))
                self._insert_events(connection, run)

    async def get(self, run_id: str, owner_id: str) -> RunSnapshot | None:
        async with self._lock:
            with self._engine.connect() as connection:
                row = connection.execute(
                    select(_runs_table.c.snapshot).where(
                        _runs_table.c.id == run_id, _runs_table.c.owner_id == owner_id,
                    )
                ).first()
            return load_run(row[0]) if row else None

    async def list(self, owner_id: str) -> list[RunSnapshot]:
        async with self._lock:
            with self._engine.connect() as connection:
                rows = connection.execute(
                    select(_runs_table.c.snapshot).where(_runs_table.c.owner_id == owner_id)
                ).all()
            return [load_run(row[0]) for row in rows]

    async def save(self, run: RunSnapshot) -> None:
        async with self._lock:
            with self._engine.begin() as connection:
                connection.execute(_runs_table.update().where(_runs_table.c.id == run.id).values(
                    owner_id=run.owner_id, snapshot=dump_run(run),
                ))
                connection.execute(_events_table.delete().where(_events_table.c.run_id == run.id))
                self._insert_events(connection, run)

    async def events(self, run_id: str, owner_id: str, after: str | None = None) -> list[RunEvent] | None:
        run = await self.get(run_id, owner_id)
        if run is None:
            return None
        rows = self._event_rows(run_id)
        events = [RunEvent.model_validate_json(row[1]) for row in rows]
        if after is None:
            return events
        for index, event in enumerate(events):
            if event.id == after:
                return events[index + 1:]
        return events

    def _event_rows(self, run_id: str) -> list[tuple]:
        with self._engine.connect() as connection:
            return connection.execute(
                select(_events_table.c.id, _events_table.c.payload)
                .where(_events_table.c.run_id == run_id)
                .order_by(_events_table.c.seq)
            ).all()

    def _insert_events(self, connection, run: RunSnapshot) -> None:
        for event in run.events:
            connection.execute(_events_table.insert().values(
                id=event.id, run_id=run.id, payload=event.model_dump_json(),
            ))
