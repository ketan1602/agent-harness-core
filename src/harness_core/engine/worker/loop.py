"""Worker: poll loop (claim, run, periodic tick) with graceful shutdown."""

import signal
import threading
import time

from harness_core.engine.ports import Engine, Metrics
from harness_core.engine.testkit.metrics import NullMetrics
from harness_core.logger import get_logger

from .registry import ActivityRegistry
from .runner import Runner

log = get_logger(__name__)


class Worker:
    def __init__(
        self,
        engine: Engine,
        registry: ActivityRegistry,
        worker_id: str,
        lease_ttl_s: float,
        metrics: Metrics | None = None,
        poll_s: float = 0.5,
        tick_every_s: float = 5.0,
    ) -> None:
        self._e, self.worker_id = engine, worker_id
        self._m = metrics or NullMetrics()
        self._runner = Runner(engine, registry, self._m, heartbeat_s=lease_ttl_s / 3)
        self._poll, self._tick_every = poll_s, tick_every_s
        self._stop, self._last_tick = threading.Event(), 0.0

    def run_once(self) -> str | None:
        """Claim and fully process one run. None when nothing was claimable."""
        lease = self._e.claim(self.worker_id)
        if lease is None:
            return None
        log.info(
            "claimed",
            trace_id=lease.run_id,
            span_id=lease.run_id,
            worker_id=self.worker_id,
            epoch=lease.epoch,
        )
        outcome = self._runner.run(lease)
        self._m.incr("worker_runs_total", outcome=outcome)
        return outcome

    def stop(self) -> None:
        """Graceful: finish the run in hand, claim no more."""
        self._stop.set()

    def run_forever(self, install_signals: bool = False) -> None:
        if install_signals:
            for sig in (signal.SIGTERM, signal.SIGINT):
                signal.signal(sig, lambda *_: self.stop())
        log.info("worker_started", worker_id=self.worker_id)
        while not self._stop.is_set():
            self._maybe_tick()
            if self.run_once() is None:
                self._stop.wait(self._poll)
        log.info("worker_stopped", worker_id=self.worker_id)

    def _maybe_tick(self) -> None:
        if time.monotonic() - self._last_tick >= self._tick_every:
            self._last_tick = time.monotonic()
            self._e.tick()
