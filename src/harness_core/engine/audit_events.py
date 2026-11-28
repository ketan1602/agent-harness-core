"""Audit event builders. Structure only: ids, states, reasons, decisions.

The Postgres trigger in migration 003 emits the same run_state and cancel_requested shapes.
"""

from harness_core.engine.models import Run, Wait


def _base(run: Run, kind: str, to: str, at: float) -> dict:
    return {
        "type": kind,
        "run_id": run.run_id,
        "trace_id": run.trace_id,
        "span_id": run.run_id,
        "owner": run.owner,
        "actor": run.actor,
        "to": to,
        "at": at,
    }


def run_state_event(old: Run | None, new: Run) -> dict | None:
    if old is not None and old.state == new.state:
        return None
    return _base(new, "run_state", new.state, new.updated_at) | {
        "from": old.state if old else None,
        "reason": new.reason,
        "epoch": new.epoch,
    }


def cancel_event(old: Run, new: Run) -> dict | None:
    if old.cancel_requested_at is not None or new.cancel_requested_at is None:
        return None
    return _base(new, "cancel_requested", "cancel_requested", new.cancel_requested_at) | {
        "state": new.state
    }


def approval_event(run: Run, wait: Wait, at: float) -> dict | None:
    if wait.kind != "approval":
        return None
    pending = wait.state == "pending"
    return _base(
        run,
        "approval_requested" if pending else "approval_decided",
        "approval_requested" if pending else wait.state,
        at,
    ) | {
        "wait_id": wait.wait_id,
        "request_id": wait.request_id,
        "decision": wait.decision,
        "approver": wait.approver,
    }
