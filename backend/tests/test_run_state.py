from __future__ import annotations

import pytest

from app.domain.run_state import InvalidTransition, transition
from app.schemas import RunStatus


def test_happy_path_transitions_are_allowed() -> None:
    assert transition(RunStatus.DRAFT, RunStatus.AWAITING_MARKET_CONFIRMATION) is RunStatus.AWAITING_MARKET_CONFIRMATION
    assert transition(RunStatus.AWAITING_MARKET_CONFIRMATION, RunStatus.QUEUED) is RunStatus.QUEUED
    assert transition(RunStatus.QUEUED, RunStatus.RUNNING) is RunStatus.RUNNING
    assert transition(RunStatus.RUNNING, RunStatus.COMPLETED) is RunStatus.COMPLETED


def test_terminal_states_allow_retry_from_partial_and_failed_only() -> None:
    assert transition(RunStatus.PARTIAL, RunStatus.QUEUED) is RunStatus.QUEUED
    assert transition(RunStatus.FAILED, RunStatus.QUEUED) is RunStatus.QUEUED


@pytest.mark.parametrize("current,target", [
    (RunStatus.DRAFT, RunStatus.RUNNING),
    (RunStatus.DRAFT, RunStatus.QUEUED),
    (RunStatus.AWAITING_MARKET_CONFIRMATION, RunStatus.RUNNING),
    (RunStatus.QUEUED, RunStatus.COMPLETED),
    (RunStatus.PARTIAL, RunStatus.COMPLETED),
    (RunStatus.PARTIAL, RunStatus.FAILED),
    (RunStatus.FAILED, RunStatus.PARTIAL),
    (RunStatus.COMPLETED, RunStatus.QUEUED),
    (RunStatus.COMPLETED, RunStatus.RUNNING),
    (RunStatus.CANCELLED, RunStatus.QUEUED),
    (RunStatus.RUNNING, RunStatus.QUEUED),
])
def test_invalid_transitions_raise(current: RunStatus, target: RunStatus) -> None:
    with pytest.raises(InvalidTransition) as excinfo:
        transition(current, target)
    assert current.value in str(excinfo.value)
    assert target.value in str(excinfo.value)


def test_running_run_can_be_cancelled() -> None:
    assert transition(RunStatus.RUNNING, RunStatus.CANCELLED) is RunStatus.CANCELLED
