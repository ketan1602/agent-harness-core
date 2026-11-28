"""Kernel Limits derived from the engine run's Budget.

The engine budget is authoritative for every field it sets; `base` fills the rest. Kernel
counters are cumulative over a run (a checkpoint restores them), so limits are absolute.
The worker's own activity step counts as one engine step, so one is reserved for it: a run
that completes on its last allowed kernel step must not trip the engine's step cap.
"""

from dataclasses import replace

from harness_core.engine.models import Budget
from harness_core.kernel.loop import Limits

RESERVED_ENGINE_STEPS = 1
_FIELDS = (
    ("max_steps", "max_steps"),
    ("max_cost", "max_cost"),
    ("max_tokens", "max_tokens"),
    ("max_wall_seconds", "max_wall_s"),  # per segment here; the engine enforces the run total
)


def limits_from_budget(budget: Budget, base: Limits) -> Limits:
    chosen = {k: getattr(budget, b) for k, b in _FIELDS if getattr(budget, b) is not None}
    if "max_steps" in chosen:
        chosen["max_steps"] = max(0, chosen["max_steps"] - RESERVED_ENGINE_STEPS)
    return replace(base, **chosen)
