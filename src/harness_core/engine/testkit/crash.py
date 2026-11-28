class SimulatedCrash(BaseException):
    """Process death. BaseException so no `except Exception` swallows it."""


class CrashInjector:
    """The engine calls at(point) between journal writes; an armed point raises once."""

    def __init__(self) -> None:
        self._armed: dict[str, int] = {}
        self.hits: list[str] = []

    def arm(self, point: str, after: int = 0) -> "CrashInjector":
        """Crash at `point` after `after` earlier passes through it."""
        self._armed[point] = after
        return self

    def at(self, point: str) -> None:
        self.hits.append(point)
        if point not in self._armed:
            return
        if self._armed[point] > 0:
            self._armed[point] -= 1
            return
        del self._armed[point]
        raise SimulatedCrash(point)
