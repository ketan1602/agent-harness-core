"""Bridge the core Metrics port to prometheus_client. Only the api layer imports this."""

from prometheus_client import CollectorRegistry, Counter, Histogram

PREFIX = "run_engine_"


class PromMetrics:
    def __init__(self, registry: CollectorRegistry | None = None) -> None:
        self.registry = registry or CollectorRegistry()
        self._metrics: dict[str, Counter | Histogram] = {}

    def _get(self, kind, name: str, labels: dict):
        metric = self._metrics.get(name)
        if metric is None:
            metric = kind(PREFIX + name, name, sorted(labels), registry=self.registry)
            self._metrics[name] = metric
        return metric.labels(**labels) if labels else metric

    def incr(self, name: str, value: float = 1, **labels: str) -> None:
        self._get(Counter, name, labels).inc(value)

    def observe(self, name: str, value: float, **labels: str) -> None:
        self._get(Histogram, name, labels).observe(value)
