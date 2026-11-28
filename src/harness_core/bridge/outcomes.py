"""Kernel stop reason -> engine run outcome, as one table. Reasons are codes, never content."""

import hashlib
import json
from dataclasses import dataclass

from harness_core.engine import states
from harness_core.kernel.loop import result as r


@dataclass(frozen=True)
class Outcome:
    state: str  # a terminal engine run state
    reason: str  # the engine run's reason code


APPROVAL_ROUNDS_EXCEEDED = "approval_rounds_exceeded"  # a bridge stop, not a kernel one
OUTCOMES: dict[str, Outcome] = {
    r.NO_TOOL_CALLS: Outcome(states.SUCCEEDED, ""),
    r.VERIFIED: Outcome(states.SUCCEEDED, "verified"),
    r.MAX_STEPS: Outcome(states.FAILED, "budget:max_steps"),
    r.MAX_COST: Outcome(states.FAILED, "budget:max_cost"),
    r.MAX_TOKENS: Outcome(states.FAILED, "budget:max_tokens"),
    r.WALL_CLOCK: Outcome(states.FAILED, "budget:max_wall_s"),
    r.MALFORMED: Outcome(states.FAILED, "malformed_replies"),
    r.STUCK_ABORT: Outcome(states.FAILED, "stuck_abort"),
    r.APPROVAL_REQUIRED: Outcome(states.FAILED, "needs_human"),  # asked, but nothing to wait on
    r.APPROVAL_INVALID: Outcome(states.FAILED, "approval_invalid"),
    r.APPROVAL_EXPIRED: Outcome(states.EXPIRED, "approval_expired"),
    APPROVAL_ROUNDS_EXCEEDED: Outcome(states.FAILED, APPROVAL_ROUNDS_EXCEEDED),
    r.VERIFY_EXHAUSTED: Outcome(states.FAILED, "verify_retries_exhausted"),
}
UNMAPPED = Outcome(states.FAILED, "unmapped_stop_reason")


def outcome_for(res: r.RunResult) -> Outcome:
    return OUTCOMES.get(res.stop_reason, UNMAPPED)


def summary_ref(res: r.RunResult) -> str:
    """The result summary stored in the engine step: codes, counts and a hash of the history."""
    body = hashlib.sha256(json.dumps(res.messages, sort_keys=True, default=str).encode())
    tokens = res.tokens_in + res.tokens_out
    return (
        f"agent:{res.status}:{res.stop_reason}:steps={res.steps}:tokens={tokens}"
        f":sha={body.hexdigest()[:16]}"
    )
