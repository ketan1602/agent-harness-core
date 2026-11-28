"""Outbox relay: deliver events to the Audit port at least once, with dedupe ids.

Rows are claimed (so concurrent relays do not both send), sent with `event_id`, then marked
sent. A crash between send and mark means a redelivery with the same `event_id`; consumers
dedupe on it. Failures retry with exponential backoff (the first retry is immediate); rows
claimed by a relay that died are released by the sweep. Content-like events are rejected
once and parked (`dead`), never sent.
"""

from harness_core.engine.errors import ContentRejected
from harness_core.engine.ports import Audit, Clock, Metrics, Store
from harness_core.engine.redaction import assert_content_free
from harness_core.engine.testkit.crash import CrashInjector
from harness_core.logger import get_logger

log = get_logger(__name__)


def backoff_s(attempts: int, base_s: float, cap_s: float) -> float:
    """Delay before the next try after `attempts` failures: 0, base, 2*base, ... capped."""
    return 0.0 if attempts <= 1 else min(cap_s, base_s * 2 ** (attempts - 2))


class Relay:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        audit: Audit | None,
        metrics: Metrics,
        crash: CrashInjector,
        batch: int = 100,
        stale_s: float = 60.0,
        base_s: float = 1.0,
        cap_s: float = 60.0,
    ) -> None:
        self._store, self._clock, self._audit, self._metrics = store, clock, audit, metrics
        self._crash, self._batch, self._stale = crash, batch, stale_s
        self._base, self._cap = base_s, cap_s

    def tick(self) -> None:
        if self._audit is None:  # no sink configured: rows simply stay pending
            return
        now = self._clock.now()
        if swept := self._store.outbox_sweep(now, self._stale):
            self._metrics.incr("outbox_swept_total", swept)
            log.warning("outbox_swept", count=swept)
        for row in self._store.outbox_claim(now, self._batch):
            self._deliver(row, now)

    def _deliver(self, row: dict, now: float) -> None:
        outbox_id, attempts = row["outbox_id"], row["attempts"]
        event = {k: v for k, v in row.items() if k not in ("outbox_id", "attempts")}
        try:
            assert_content_free(event, "event")
        except ContentRejected as exc:
            self._store.outbox_fail(outbox_id, now, dead=True)
            self._metrics.incr("outbox_rejected_total")
            log.error(
                "outbox_rejected",
                outbox_id=outbox_id,
                trace_id=event.get("trace_id"),
                error=str(exc),
            )
            return
        try:
            self._audit.emit(event | {"event_id": f"evt-{outbox_id}"})
            self._crash.at("outbox.after_emit")
        except Exception as exc:  # noqa: BLE001 - sink down: logged, row kept, retried
            delay = backoff_s(attempts + 1, self._base, self._cap)
            self._store.outbox_fail(outbox_id, now + delay)
            self._metrics.incr("outbox_failed_total")
            log.warning(
                "outbox_delivery_failed",
                outbox_id=outbox_id,
                attempts=attempts + 1,
                trace_id=event.get("trace_id"),
                error_type=type(exc).__name__,
                retry_in_s=delay,
            )
            return
        self._store.outbox_mark_sent(outbox_id)
        self._metrics.incr("outbox_relayed_total")
