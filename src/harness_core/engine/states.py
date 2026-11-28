"""Run state machine: a transition table. Terminal states are immutable."""

from harness_core.logger import get_logger

from .errors import InvalidTransition

log = get_logger(__name__)

QUEUED, RUNNING, WAITING = "queued", "running", "waiting"
SUCCEEDED, FAILED, CANCELLED, EXPIRED = "succeeded", "failed", "cancelled", "expired"
TERMINAL = frozenset({SUCCEEDED, FAILED, CANCELLED, EXPIRED})
_STOPS = {FAILED, CANCELLED, EXPIRED}

TRANSITIONS: dict[str, frozenset[str]] = {
    QUEUED: frozenset({RUNNING} | _STOPS),
    RUNNING: frozenset({WAITING, QUEUED, SUCCEEDED} | _STOPS),
    WAITING: frozenset({QUEUED} | _STOPS),
    **{state: frozenset() for state in TERMINAL},
}


def is_terminal(state: str) -> bool:
    return state in TERMINAL


def validate_transition(current: str, target: str) -> None:
    """Raise InvalidTransition unless current -> target is allowed."""
    if current not in TRANSITIONS or target not in TRANSITIONS:
        raise InvalidTransition(f"unknown state in {current!r} -> {target!r}")
    if target not in TRANSITIONS[current]:
        kind = "terminal state is immutable" if is_terminal(current) else "not allowed"
        log.warning("transition_rejected", current=current, target=target)
        raise InvalidTransition(f"{current} -> {target}: {kind}")
