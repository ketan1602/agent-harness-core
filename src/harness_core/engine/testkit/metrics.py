from collections import Counter


class InMemoryMetrics:
    """Metrics fake: counters keyed by (name, sorted labels); observations as lists."""

    def __init__(self) -> None:
        self.counters: Counter = Counter()
        self.observations: list[tuple[str, float, dict]] = []

    def incr(self, name: str, value: float = 1, **labels: str) -> None:
        self.counters[(name, tuple(sorted(labels.items())))] += value

    def observe(self, name: str, value: float, **labels: str) -> None:
        self.observations.append((name, value, labels))

    def count(self, name: str, **labels: str) -> float:
        want = set(labels.items())
        return sum(v for (n, lab), v in self.counters.items() if n == name and want <= set(lab))


class NullMetrics:
    def incr(self, name: str, value: float = 1, **labels: str) -> None:
        pass

    def observe(self, name: str, value: float, **labels: str) -> None:
        pass
