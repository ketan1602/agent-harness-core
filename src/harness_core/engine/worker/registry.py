"""Activity registry: workflow_hash -> named activity. New activities add a registration only."""

from collections.abc import Callable
from dataclasses import dataclass

from .context import ActivityResult, StepContext

ActivityFn = Callable[[StepContext], ActivityResult | str | None]


@dataclass(frozen=True)
class Activity:
    name: str
    fn: ActivityFn
    idempotent: bool = True


class ActivityRegistry:
    def __init__(self) -> None:
        self._items: dict[str, Activity] = {}

    def register(self, name: str, idempotent: bool = True):
        """Decorator. The run's workflow_hash selects the activity by name."""

        def deco(fn: ActivityFn) -> ActivityFn:
            if name in self._items:
                raise ValueError(f"activity {name!r} already registered")
            self._items[name] = Activity(name, fn, idempotent)
            return fn

        return deco

    def get(self, name: str) -> Activity | None:
        return self._items.get(name)
