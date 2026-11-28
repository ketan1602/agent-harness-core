"""Bridge-level stops that are neither a kernel stop reason nor an engine fencing error."""


class EngineStopped(Exception):
    """The engine ended the run itself (for example an exceeded budget) while the loop ran."""

    def __init__(self, state: str, reason: str) -> None:
        super().__init__(f"engine ended the run: {state} ({reason})")
        self.state, self.reason = state, reason


class ToolInDoubt(Exception):
    """A non-idempotent tool call was started and never recorded as done: a human must decide.

    The engine applies the same rule to a started non-idempotent step after a lost lease.
    """

    def __init__(self, call_id: str) -> None:
        super().__init__(f"tool call {call_id} started but has no recorded result")
        self.call_id = call_id
