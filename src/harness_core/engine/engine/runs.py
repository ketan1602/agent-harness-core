"""Run record helpers: fencing and the single state-change path."""

from dataclasses import replace

from harness_core.engine import states
from harness_core.engine.errors import RunCancelled, StaleEpoch
from harness_core.engine.models import Run
from harness_core.engine.ports import Clock, Store
from harness_core.logger import get_logger

log = get_logger(__name__)


def load(store: Store, run_id: str) -> Run:
    run = store.get_run(run_id)
    if run is None:
        raise LookupError(f"unknown run {run_id}")
    return run


def fence(store: Store, run_id: str, epoch: int, allow_cancelled: bool = False) -> Run:
    """Return the run if `epoch` is current and running, else StaleEpoch. A cancel request
    raises RunCancelled (the cooperative signal) unless `allow_cancelled` (finish uses it)."""
    run = load(store, run_id)
    if epoch != run.epoch or run.state != states.RUNNING:
        log.warning("fencing_rejected", trace_id=run_id, epoch=epoch, current=run.epoch)
        raise StaleEpoch(f"{run_id}: epoch {epoch} is not current ({run.epoch})")
    if run.cancel_requested_at is not None and not allow_cancelled:
        raise RunCancelled(run_id)
    return run


def transition(
    store: Store,
    clock: Clock,
    run: Run,
    target: str,
    reason: str = "",
    fence_epoch: int | None = None,
    **changes,
) -> Run:
    """Move a run to `target` through the state machine and persist it."""
    states.validate_transition(run.state, target)
    updated = replace(run, state=target, reason=reason, updated_at=clock.now(), **changes)
    store.put_run(updated, fence_epoch)
    log.info(
        "run_state",
        trace_id=run.run_id,
        span_id=run.run_id,
        state=target,
        reason=reason,
        epoch=updated.epoch,
    )
    return updated
