"""BudgetLedger: atomic reservation of child budget slices out of a parent's remainder.

Rules (also the contract the tests pin down):

* The pool starts as the parent's remainder: its limit minus what it already used, per dimension
  (steps, cost, tokens, wall seconds), never below zero.
* `reserve(want)` takes, per dimension, min(requested, pool) in one locked step. The sum of all live
  reservations can therefore never exceed the pool the ledger started with.
* A request that does not fit is SHRUNK to what is left. It is REFUSED (`SubagentRefused`, pool
  untouched) only when a dimension has nothing left, because such a child could not make one model
  call. Reservations are served first come, first served.
* `release(reservation, usage)` reconciles actual use: whatever the child did not use goes back to
  the pool and is available to LATER reservations only. A child already running keeps the slice it
  was given. `release(reservation)` with no usage returns nothing (fail closed, used for a child
  that crashed and whose consumption is unknown).
* Steps and the reserved slice are hard ceilings. Cost, tokens and wall time are checked by the loop
  before each model call, so one call can overshoot. An overshoot is booked against the pool as debt
  (the pool goes negative, `overrun()` reports it) and is repaid by later returns before any new
  slice is handed out.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

from harness_core.kernel.loop import Limits
from harness_core.kernel.subagents.spawn import cap_limits
from harness_core.kernel.subagents.spec import ParentConfig, SubagentRefused

# limit field -> Usage field
_DIMS = {
    "max_steps": "steps",
    "max_cost": "cost",
    "max_wall_seconds": "seconds",
    "max_tokens": "tokens",
}


@dataclass(frozen=True)
class Usage:
    steps: int = 0
    cost: float = 0.0
    tokens: int = 0
    seconds: float = 0.0


@dataclass(frozen=True)
class Reservation:
    id: int
    limits: Limits


class BudgetLedger:
    def __init__(self, parent: ParentConfig) -> None:
        self._lock = threading.Lock()
        self._parent_limits = parent.limits
        start = cap_limits(parent, None)
        self._pool = {d: getattr(start, d) for d in _DIMS}
        self._live: dict[int, Reservation] = {}
        self._used = {d: 0 for d in _DIMS}
        self._ids = 0

    def reserve(self, want: Limits | None = None) -> Reservation:
        w = want or self._parent_limits
        with self._lock:
            slice_ = {d: min(getattr(w, d), max(self._pool[d], 0)) for d in _DIMS}
            empty = sorted(d for d, v in slice_.items() if v <= 0)
            if empty:
                raise SubagentRefused(f"no budget left to reserve for: {empty}")
            for d, v in slice_.items():
                self._pool[d] -= v
            self._ids += 1
            limits = Limits(
                max_malformed=min(w.max_malformed, self._parent_limits.max_malformed), **slice_
            )
            self._live[self._ids] = Reservation(self._ids, limits)
            return self._live[self._ids]

    def release(self, reservation: Reservation, usage: Usage | None = None) -> None:
        with self._lock:
            if self._live.pop(reservation.id, None) is None:
                raise ValueError(f"reservation {reservation.id} is not live")
            for d, field_name in _DIMS.items():
                held = getattr(reservation.limits, d)
                used = held if usage is None else getattr(usage, field_name)
                self._pool[d] += held - used
                self._used[d] += used

    def available(self) -> Limits:
        """What a reservation made now could get at most (never negative)."""
        with self._lock:
            return Limits(
                max_malformed=self._parent_limits.max_malformed,
                **{d: max(v, 0) for d, v in self._pool.items()},
            )

    def share(self, count: int) -> Limits:
        """An equal 1/count of what is available now (integers rounded down)."""
        a = self.available()
        return Limits(
            max_steps=a.max_steps // count,
            max_cost=a.max_cost / count,
            max_wall_seconds=a.max_wall_seconds / count,
            max_malformed=a.max_malformed,
            max_tokens=a.max_tokens // count,
        )

    def consumed(self) -> Usage:
        """Reconciled actual use of all released reservations."""
        with self._lock:
            return Usage(**{f: self._used[d] for d, f in _DIMS.items()})

    def overrun(self) -> Usage:
        """Debt from reconciled use that went beyond the slices (zero in the normal case)."""
        with self._lock:
            return Usage(**{f: max(-self._pool[d], 0) for d, f in _DIMS.items()})
