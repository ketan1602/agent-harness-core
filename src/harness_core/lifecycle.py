from datetime import UTC, datetime
from enum import Enum

from harness_core.logger import get_logger

logger = get_logger(__name__)


class AgentLifecycleState(str, Enum):
    INITIALISING = "INITIALISING"
    READY        = "READY"
    RUNNING      = "RUNNING"
    COMPLETED    = "COMPLETED"
    FAILED       = "FAILED"
    SHUTDOWN     = "SHUTDOWN"


VALID_TRANSITIONS: dict[AgentLifecycleState, list[AgentLifecycleState]] = {
    AgentLifecycleState.INITIALISING: [AgentLifecycleState.READY, AgentLifecycleState.FAILED],
    AgentLifecycleState.READY:        [AgentLifecycleState.RUNNING, AgentLifecycleState.SHUTDOWN],
    AgentLifecycleState.RUNNING:      [AgentLifecycleState.COMPLETED, AgentLifecycleState.FAILED],
    AgentLifecycleState.COMPLETED:    [AgentLifecycleState.READY, AgentLifecycleState.SHUTDOWN],
    AgentLifecycleState.FAILED:       [AgentLifecycleState.READY, AgentLifecycleState.SHUTDOWN],
    AgentLifecycleState.SHUTDOWN:     [],
}


class InvalidStateTransitionError(Exception):
    pass


class LifecycleManager:
    def __init__(self, agent_name: str, run_id: str) -> None:
        self._agent_name = agent_name
        self._run_id = run_id
        self._state = AgentLifecycleState.INITIALISING
        self._history: list[dict] = []
        self._record_transition(AgentLifecycleState.INITIALISING, "initialised")

    def transition(self, new_state: AgentLifecycleState, reason: str = "") -> None:
        """Transition to new_state. Raises InvalidStateTransitionError if not allowed."""
        allowed = VALID_TRANSITIONS.get(self._state, [])
        if new_state not in allowed:
            raise InvalidStateTransitionError(
                f"Cannot transition from {self._state} to {new_state}. "
                f"Allowed: {[s.value for s in allowed]}"
            )
        self._state = new_state
        self._record_transition(new_state, reason)

    def current_state(self) -> AgentLifecycleState:
        return self._state

    def state_history(self) -> list[dict]:
        return self._history.copy()

    def assert_can_run(self) -> None:
        if self._state != AgentLifecycleState.READY:
            raise InvalidStateTransitionError(
                f"Agent must be in READY state to run. Current state: {self._state}"
            )

    def _record_transition(self, state: AgentLifecycleState, reason: str) -> None:
        entry = {
            "state": state.value,
            "timestamp": datetime.now(UTC).isoformat(),
            "reason": reason,
        }
        self._history.append(entry)
        logger.info(
            "lifecycle_transition",
            agent=self._agent_name,
            run_id=self._run_id,
            state=state.value,
            reason=reason,
        )
