"""Concurrent tick() calls on Postgres: no errors, no double reclaim, no duplicate delivery.

Needs a server: skipped unless HARNESS_ENGINE_TEST_DSN is set.
"""

import threading
from concurrent.futures import ThreadPoolExecutor

from harness_core.engine.engine import Engine
from harness_core.engine.testkit import FakeAudit
from tests.engine.postgres.support import DbClock, fresh_store, require_dsn

RUNS, TICKERS = 12, 6


def test_concurrent_ticks_reclaim_each_run_once_and_deliver_each_event_once():
    store = fresh_store(require_dsn())
    clock, audit = DbClock(store), FakeAudit()

    def make():
        return Engine(store=store, clock=clock, lease_ttl_s=30, audit=audit)

    engine = make()
    ids = [engine.start_run("o", "a", "wf").run_id for _ in range(RUNS)]
    for i in range(RUNS):
        assert engine.claim(f"w{i}")
    clock.advance(31)  # every lease expired
    barrier, engines = threading.Barrier(TICKERS), [make() for _ in range(TICKERS)]

    def tick(e):
        barrier.wait()
        e.tick()

    with ThreadPoolExecutor(TICKERS) as pool:
        for future in [pool.submit(tick, e) for e in engines]:
            future.result()  # re-raises any exception from a ticker
    engine.tick()
    runs = [engine.get_run(r) for r in ids]
    assert all(r.state == "queued" and r.epoch == 2 for r in runs)  # claim + one reclaim
    event_ids = [e["event_id"] for e in audit.events]
    assert len(event_ids) == len(set(event_ids))  # claimed rows: no duplicate delivery
    assert store.outbox_pending() == []
    for rid in ids:
        assert [e["to"] for e in audit.events if e["run_id"] == rid] == [
            "queued",
            "running",
            "queued",
        ]
