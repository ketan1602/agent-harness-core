"""Wait kinds as a registry: how each opens, is polled, and times out. New kind = new entry."""

from collections.abc import Callable
from dataclasses import dataclass

from harness_core.engine import states
from harness_core.engine.models import Run, Wait
from harness_core.engine.ports import Approvals, ApprovalStatus, Store
from harness_core.logger import get_logger

log = get_logger(__name__)


@dataclass(frozen=True)
class Verdict:
    """How a wait ends. run_state is 'queued' (resume) or 'failed'."""

    wait_state: str
    decision: str
    run_state: str = "queued"
    reason: str = ""
    approver: str | None = None
    signal_id: str | None = None


POLICIES = {
    "fail": Verdict("timed_out", "timeout", "failed", "wait_timeout"),
    "escalate": Verdict("timed_out", "timeout", "failed", "needs_human"),
    "continue_with_default": Verdict("timed_out", "default"),
}


def _by_policy(wait: Wait) -> Verdict:
    return POLICIES[wait.policy]


def _approved(status: ApprovalStatus, run: Run, wait: Wait) -> Verdict:
    """Separation of duties: the approver must be known and must not be the actor."""
    if status.approver is None:
        return Verdict("rejected", "refused", "failed", "approver_unknown")
    if status.approver == run.actor:
        return Verdict("rejected", "refused", "failed", "approver_is_actor", status.approver)
    return Verdict("released", "approved", approver=status.approver)


_APPROVAL = {
    "pending": lambda status, run, wait: None,
    "approved": _approved,
    "denied": lambda status, run, wait: Verdict("rejected", "denied", approver=status.approver),
    "expired": lambda status, run, wait: _by_policy(wait),
}


def _approval_open(
    store: Store, approvals: Approvals | None, run: Run, target: str, wait_id: str
) -> str | None:
    if approvals is None:
        raise RuntimeError("approval waits need an Approvals port")
    return approvals.ask(run.run_id, run.actor, target, idempotency_key=wait_id)


def _child_open(store: Store, approvals, run: Run, target: str, wait_id: str) -> None:
    child = store.get_run(target)
    if child is None or child.parent_run_id != run.run_id:
        raise ValueError(f"child wait target {target!r} is not a child of {run.run_id}")


def _child_poll(store: Store, approvals, wait: Wait, run: Run) -> Verdict | None:
    """Released when the child is terminal; the decision is the child's final state."""
    child = store.get_run(wait.target)
    if child is not None and states.is_terminal(child.state):
        return Verdict("released", child.state)
    return None


def _approval_poll(store: Store, approvals: Approvals, wait: Wait, run: Run) -> Verdict | None:
    status = approvals.status(wait.request_id)
    handler = _APPROVAL.get(status.decision)
    if handler is None:
        log.warning("approval_status_unknown", trace_id=run.run_id, decision=status.decision)
        return None
    return handler(status, run, wait)


def _event_poll(store: Store, approvals, wait: Wait, run: Run) -> Verdict | None:
    """The oldest undelivered signal with the awaited name releases the wait."""
    sig = next(
        (s for s in store.list_signals(run.run_id) if s.name == wait.target and not s.delivered),
        None,
    )
    return Verdict("released", sig.signal_id, signal_id=sig.signal_id) if sig else None


def _never(store: Store, approvals, wait: Wait, run: Run) -> Verdict | None:
    return None


@dataclass(frozen=True)
class WaitKind:
    open: Callable[[Store, Approvals | None, Run, str, str], str | None]
    poll: Callable[[Store, Approvals | None, Wait, Run], Verdict | None]
    on_timeout: Callable[[Wait], Verdict]
    needs_timeout: bool = False


KINDS = {
    "approval": WaitKind(_approval_open, _approval_poll, _by_policy),
    "event": WaitKind(lambda *_: None, _event_poll, _by_policy),
    "timer": WaitKind(
        lambda *_: None, _never, lambda wait: Verdict("released", "fired"), needs_timeout=True
    ),
    "child": WaitKind(_child_open, _child_poll, _by_policy),
}


def validate_wait(kind: str, timeout_s: float | None, policy: str) -> WaitKind:
    """The WaitKind for a request, or ValueError for an unknown kind or policy."""
    if kind not in KINDS:
        raise ValueError(f"unsupported wait kind {kind!r}: one of {sorted(KINDS)}")
    if policy not in POLICIES:
        raise ValueError(f"unknown wait policy {policy!r}")
    if KINDS[kind].needs_timeout and timeout_s is None:
        raise ValueError(f"{kind} wait needs timeout_s")
    return KINDS[kind]


def next_wait_id(store: Store, run_id: str) -> str:
    """`<run_id>:w<n>`: stable across a crash and retry, because approval asks are keyed on it."""
    prior = store.get_wait(run_id)
    return f"{run_id}:w{int(prior.wait_id.rsplit(':w', 1)[1]) + 1 if prior else 1}"
