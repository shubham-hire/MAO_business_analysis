from __future__ import annotations

from typing import Protocol

from app.domain.run_snapshot import RunSnapshot
from app.schemas import RunEvent


class RunRepository(Protocol):
    """Persistence boundary for run snapshots.

    Implementations must scope every read by owner_id, return defensive copies
    (callers mutate the returned snapshot and save it back), and support the
    event cursor contract: `after=None` returns all events, a known event id
    returns the events recorded after it.
    """

    async def create(self, run: RunSnapshot) -> None: ...

    async def get(self, run_id: str, owner_id: str) -> RunSnapshot | None: ...

    async def list(self, owner_id: str) -> list[RunSnapshot]: ...

    async def save(self, run: RunSnapshot) -> None: ...

    async def events(self, run_id: str, owner_id: str, after: str | None = None) -> list[RunEvent] | None: ...
