import pytest

from harness_core.engine.errors import InvalidTransition
from harness_core.engine.states import (
    TERMINAL,
    TRANSITIONS,
    is_terminal,
    validate_transition,
)

ALLOWED = [
    ("queued", "running"),
    ("running", "waiting"),
    ("waiting", "queued"),
    ("running", "queued"),
    ("running", "succeeded"),
    ("waiting", "expired"),
    ("queued", "cancelled"),
    ("running", "failed"),
]
FORBIDDEN = [
    ("queued", "waiting"),
    ("queued", "succeeded"),
    ("waiting", "running"),
    ("waiting", "succeeded"),
    ("running", "running"),
]


@pytest.mark.parametrize("a,b", ALLOWED)
def test_allowed(a, b):
    validate_transition(a, b)


@pytest.mark.parametrize("a,b", FORBIDDEN)
def test_forbidden(a, b):
    with pytest.raises(InvalidTransition):
        validate_transition(a, b)


def test_terminal_states_have_no_exits():
    assert all(is_terminal(s) and not TRANSITIONS[s] for s in TERMINAL)


def test_unknown_state_rejected():
    with pytest.raises(InvalidTransition, match="unknown"):
        validate_transition("queued", "bogus")


def test_error_message_names_terminal():
    with pytest.raises(InvalidTransition, match="immutable"):
        validate_transition("succeeded", "running")
