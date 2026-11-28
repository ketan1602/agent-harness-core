"""Postgres-specific store behaviour. Needs a server: skipped unless HARNESS_ENGINE_TEST_DSN is set."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from harness_core.engine.engine import Engine
from harness_core.engine.errors import StaleEpoch
from harness_core.engine.models import Run, Step, Usage
from harness_core.engine.stores.postgres import DbClock, PostgresStore, migrate
from tests.engine.postgres.support import fresh_store, require_dsn

MIGRATIONS = [
    "001_init.sql",
    "002_fair_claim.sql",
    "003_outbox_relay.sql",
    "004_caller_correlation.sql",
]


def _run(rid="r1", **kw):
    return Run(rid, "o1", "a1", "wf", created_at=1.0, updated_at=1.0, **kw)


def test_migrate_is_idempotent():
    dsn = require_dsn()
    assert migrate(dsn) == migrate(dsn) == MIGRATIONS


def test_two_concurrent_claimers_one_winner(store):
    store.put_run(_run())
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda i: store.claim_next(f"w{i}", 30), range(8)))
    winners = [lease for lease in results if lease]
    assert len(winners) == 1 and winners[0].epoch == 1
    assert store.get_run("r1").state == "running"


def test_skip_locked_gives_distinct_runs(store):
    for i in range(4):
        store.put_run(_run(f"r{i}"))
    with ThreadPoolExecutor(4) as pool:
        leases = pool.map(lambda i: store.claim_next(f"w{i}", 30), range(4))
        got = [lease.run_id for lease in leases]
    assert sorted(got) == ["r0", "r1", "r2", "r3"]


def test_stale_epoch_write_rejected(store):
    store.put_run(_run())
    lease = store.claim_next("w1", 30)
    step = Step("r1", 1, "s1", "k", True, started_at=1.0)
    store.put_step(step, lease.epoch)
    with pytest.raises(StaleEpoch):
        store.put_step(step, lease.epoch + 1)
    with pytest.raises(StaleEpoch):
        store.put_step_and_run(step, store.get_run("r1"), lease.epoch - 1)
    with pytest.raises(StaleEpoch):
        store.put_run(store.get_run("r1"), epoch=lease.epoch - 1)
    with pytest.raises(StaleEpoch):
        store.renew_lease("r1", 99, 30)


def test_write_after_run_left_running_rejected(store):
    store.put_run(_run())
    lease = store.claim_next("w1", 30)
    store.put_run(replace(store.get_run("r1"), state="queued", epoch=lease.epoch + 1))
    with pytest.raises(StaleEpoch):
        store.put_step(Step("r1", 1, "s1", "k", True, started_at=1.0), lease.epoch)


def test_duplicate_owner_dedupe_key_maps_to_duplicate_run(store):
    from harness_core.engine.errors import DuplicateRun

    store.put_run(_run("r1", dedupe_key="d"))
    with pytest.raises(DuplicateRun):
        store.put_run(_run("r2", dedupe_key="d"))
    assert store.find_by_dedupe("o1", "d").run_id == "r1"


def test_expiry_uses_database_clock(store):
    store.put_run(_run())
    lease = store.claim_next("w1", 30)
    assert store.expired_runs() == []
    store.advance_db_clock(31)
    assert [r.run_id for r in store.expired_runs()] == ["r1"]
    assert store.get_lease("r1").expires_at == lease.expires_at


def test_outbox_event_commits_with_state_change(store):
    store.put_run(_run())  # the trigger writes the run_state event in the same transaction
    lease = store.claim_next("w1", 30)
    run = replace(store.get_run("r1"), state="succeeded")
    with pytest.raises(StaleEpoch):  # rolled back: no event for the rejected write
        store.put_run(run, epoch=lease.epoch + 5, event={"to": "extra"})
    assert [e["to"] for e in store.outbox_pending()] == ["queued", "running"]
    store.put_run(run, epoch=lease.epoch, event={"to": "extra"})
    assert [e["to"] for e in store.outbox_pending()] == ["queued", "running", "succeeded", "extra"]


def test_production_engine_now_has_no_offset():
    dsn = require_dsn()
    migrate(dsn)  # replaces any test clock left by an earlier fixture
    row = PostgresStore(dsn)._one("SELECT engine_now() - extract(epoch FROM now()) AS d")
    assert row["d"] == 0
    assert not hasattr(PostgresStore, "advance_db_clock")


def test_fenced_put_run_never_overwrites_usage(store):
    store.put_run(_run())
    lease = store.claim_next("w1", 30)
    stale_view = store.get_run("r1")
    step = Step("r1", 1, "s1", "k", True, state="completed", started_at=1.0)
    store.put_step_and_run(step, replace(stale_view, usage=Usage(1, 50, 0.5)), lease.epoch)
    store.put_run(replace(stale_view, state="queued", epoch=lease.epoch + 1), epoch=lease.epoch)
    got = store.get_run("r1")
    assert (got.state, got.epoch, got.usage.tokens) == ("queued", lease.epoch + 1, 50)
    with pytest.raises(StaleEpoch):  # a second reclaim with the old epoch is rejected
        store.put_run(replace(stale_view, state="queued", epoch=lease.epoch + 1), epoch=lease.epoch)


def test_claim_indexes_exist_and_move_run_is_fenced(store):
    names = {r["indexname"] for r in store._all("SELECT indexname FROM pg_indexes")}
    assert {"runs_claim_fresh_idx", "runs_claim_resumed_idx"} <= names
    store.put_run(_run("m1"))
    with pytest.raises(StaleEpoch):  # queued, not running at epoch 0
        store.move_run(_run("m1", state="cancelled"), 0, "running")
    store.move_run(_run("m1", state="cancelled"), 0, "queued")
    assert store.get_run("m1").state == "cancelled"


def test_concurrent_first_deliveries_with_one_dedupe_key_share_a_run():
    store = fresh_store(require_dsn())
    engine = Engine(store, DbClock(store), 30)
    with ThreadPoolExecutor(8) as pool:
        runs = list(
            pool.map(lambda _: engine.start_run("o1", "a1", "wf", dedupe_key="race"), range(8))
        )
    assert len({r.run_id for r in runs}) == 1 and len(engine.list_runs("o1")) == 1
