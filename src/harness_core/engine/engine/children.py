"""Child runs: depth cap, and budget and deadline capped by the parent's remainder."""

from dataclasses import replace

from harness_core.engine import states
from harness_core.engine.models import Budget
from harness_core.engine.ports import Store

_COUNTED = {"max_steps": "steps", "max_tokens": "tokens", "max_cost": "cost"}


def _cap(child: float | None, remaining: float | None) -> float | None:
    if remaining is None:
        return child
    remaining = max(remaining, 0)
    return remaining if child is None else min(child, remaining)


def derive(
    store: Store,
    parent_id: str,
    budget: Budget,
    deadline_at: float | None,
    now: float,
    max_depth: int,
) -> tuple[int, Budget, float | None]:
    """Return (depth, budget, deadline_at) for a child of `parent_id`, or raise ValueError."""
    parent = store.get_run(parent_id)
    if parent is None:
        raise ValueError(f"unknown parent run {parent_id}")
    if states.is_terminal(parent.state):
        raise ValueError(f"parent run {parent_id} is {parent.state}")
    if parent.depth + 1 > max_depth:
        raise ValueError(f"child depth {parent.depth + 1} exceeds max depth {max_depth}")
    caps = {}
    for limit, used in _COUNTED.items():
        top = getattr(parent.budget, limit)
        remaining = None if top is None else top - getattr(parent.usage, used)
        caps[limit] = _cap(getattr(budget, limit), remaining)
    wall = parent.budget.max_wall_s
    caps["max_wall_s"] = _cap(
        budget.max_wall_s, None if wall is None else wall - (now - parent.created_at)
    )
    deadline = deadline_at if parent.deadline_at is None else _cap(deadline_at, parent.deadline_at)
    return parent.depth + 1, replace(budget, **caps), deadline
