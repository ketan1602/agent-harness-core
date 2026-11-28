"""Claim order: fair FIFO with a per-owner running limit and a bounded resume yield.

Never-started runs queue at created_at; a resumed run (epoch > 0) queues at the time it
returned to `queued` plus `yield_s`. Fresh arrivals inside that window go first, after
which plain FIFO applies, so a resumed run waits at most `yield_s` extra: no starvation.
The Postgres claim statement mirrors this order.
"""

from collections import Counter

from harness_core.engine.models import Run


def queue_key(run: Run, yield_s: float) -> tuple[float, int]:
    entered = run.created_at if run.epoch == 0 else run.updated_at + yield_s
    return (entered, min(run.epoch, 1))  # ties: first listed (insertion order)


def pick_next(
    queued: list[Run], running: list[Run], owner_limit: int | None, yield_s: float
) -> Run | None:
    """The next claimable run: not cancel-flagged, owner under its running limit."""
    counts = Counter(r.owner for r in running)
    eligible = [
        r
        for r in queued
        if r.cancel_requested_at is None and (owner_limit is None or counts[r.owner] < owner_limit)
    ]
    return min(eligible, key=lambda r: queue_key(r, yield_s), default=None)
