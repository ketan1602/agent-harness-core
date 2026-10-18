import pytest

from harness_core.lifecycle import (
    AgentLifecycleState,
    InvalidStateTransitionError,
    LifecycleManager,
)


def test_valid_transitions():
    lm = LifecycleManager("agent", "run-1")
    lm.transition(AgentLifecycleState.READY, "ready")
    lm.transition(AgentLifecycleState.RUNNING, "running")
    lm.transition(AgentLifecycleState.COMPLETED, "done")
    assert lm.current_state() == AgentLifecycleState.COMPLETED


def test_invalid_transition_raises():
    lm = LifecycleManager("agent", "run-1")
    lm.transition(AgentLifecycleState.READY, "ready")
    lm.transition(AgentLifecycleState.RUNNING, "running")
    with pytest.raises(InvalidStateTransitionError):
        lm.transition(AgentLifecycleState.INITIALISING, "back")


def test_history_records_all_transitions():
    lm = LifecycleManager("agent", "run-1")
    lm.transition(AgentLifecycleState.READY, "ready")
    lm.transition(AgentLifecycleState.RUNNING, "running")
    states = [h["state"] for h in lm.state_history()]
    assert states == ["INITIALISING", "READY", "RUNNING"]


def test_assert_can_run_passes_when_ready():
    lm = LifecycleManager("agent", "run-1")
    lm.transition(AgentLifecycleState.READY, "ready")
    lm.assert_can_run()


def test_assert_can_run_raises_when_not_ready():
    lm = LifecycleManager("agent", "run-1")
    with pytest.raises(InvalidStateTransitionError):
        lm.assert_can_run()
