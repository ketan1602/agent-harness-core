"""Store statements for moves, claims, leases, waits, signals, timers and the outbox.

Runs on a recording fake connection, not a server: see fakes.py for what that proves.
"""

from dataclasses import replace

import pytest

from harness_core.engine.errors import StaleEpoch
from harness_core.engine.models import Signal, Timer, Wait
from tests.engine.postgres.fakes import Result
from tests.engine.postgres.statements.conftest import RUN


def test_move_run_is_conditional_on_epoch_and_from_state(store, rec):
    store.move_run(replace(RUN, state="cancelled", reason="r"), 2, "queued")
    sql, params = rec.last.statements[0]
    assert "WHERE run_id = %s AND epoch = %s AND state = %s" in sql
    assert params == ("cancelled", "r", 2.0, "r1", 2, "queued")
    rec.when("UPDATE runs SET state", Result(rowcount=0))
    with pytest.raises(StaleEpoch):
        store.move_run(RUN, 2, "queued")


def test_claim_takes_the_advisory_lock_only_with_an_owner_limit(store, rec):
    row = {"run_id": "r1", "worker_id": "w", "epoch": 1, "expires_at": 9.0}
    rec.when("WITH fresh", Result(rows=[row]))
    lease = store.claim_next("w", 30)
    assert lease.run_id == "r1" and lease.epoch == 1
    assert len(rec.sql()) == 1 and "FOR UPDATE SKIP LOCKED" in rec.sql()[0]
    store.claim_next("w", 30, owner_limit=2, yield_s=5.0)
    lock, claim = rec.sql()
    assert "pg_advisory_xact_lock" in lock and "WITH fresh" in claim
    assert rec.last.statements[1][1] == {"w": "w", "ttl": 30, "lim": 2, "y": 5.0}


def test_claim_with_nothing_queued_is_none_and_expiry_uses_the_database_clock(store, rec):
    rec.when("WITH fresh", Result(rows=[]))
    assert store.claim_next("w", 30) is None
    store.expired_runs()
    assert "engine_now()" in rec.sql()[0] and "expires_at <=" in rec.sql()[0]


def test_renew_is_fenced_and_a_miss_is_stale(store, rec):
    rec.when("UPDATE leases", Result(rows=[]))
    with pytest.raises(StaleEpoch):
        store.renew_lease("r1", 9, 30)
    sql, params = rec.last.statements[0]
    assert "r.epoch = %s AND r.state = 'running'" in sql and params == (30, "r1", 9)


def test_wait_and_run_move_first_then_wait_signal_event_in_one_transaction(store, rec):
    rec.when("INSERT INTO outbox", Result(rows=[{"outbox_id": 1}]))
    wait = Wait("r1:w1", "r1", "event", "t", created_at=1.0)
    store.put_wait_and_run(wait, RUN, 2, "running", signal_id="s1", event={"to": "waiting"})
    kinds = [s.split()[0] + " " + s.split()[1] for s in rec.sql()]
    assert kinds == ["UPDATE runs", "INSERT INTO", "UPDATE signals", "INSERT INTO"]
    assert len(rec.connections) == 1 and rec.last.committed


def test_wait_and_run_stale_move_writes_no_wait(store, rec):
    rec.when("UPDATE runs SET state", Result(rowcount=0))
    with pytest.raises(StaleEpoch):
        store.put_wait_and_run(Wait("w", "r1", "event", "t"), RUN, 2, "running")
    assert len(rec.sql()) == 1 and rec.last.rolled_back


def test_add_signal_reports_whether_it_was_new(store, rec):
    sig = Signal("s1", "r1", "go", received_at=1.0)
    assert store.add_signal(sig) is True
    assert rec.sql()[0].endswith("ON CONFLICT (run_id, signal_id) DO NOTHING")
    rec.when("DO NOTHING", Result(rowcount=0))
    assert store.add_signal(sig) is False


def test_timer_and_due_timer_statements(store, rec):
    store.put_timer(Timer("t1", "r1", 5.0, "wait_timeout"))
    assert "ON CONFLICT (timer_id) DO UPDATE" in rec.sql()[0]
    rec.when(
        "FROM timers",
        Result(
            rows=[{"timer_id": "t", "run_id": "r1", "due_at": 1.0, "purpose": "p", "fired": False}]
        ),
    )
    assert [t.timer_id for t in store.due_timers(9.0)] == ["t"]
    assert rec.last.statements[0][1] == (9.0,) and "NOT fired AND due_at <= %s" in rec.sql()[0]


def test_outbox_claim_is_sorted_and_settlement_statements(store, rec):
    rows = [
        {"outbox_id": 2, "payload": {"to": "b"}, "attempts": 1},
        {"outbox_id": 1, "payload": {"to": "a"}, "attempts": 0},
    ]
    rec.when("WITH c AS", Result(rows=rows))
    got = store.outbox_claim(10.0, 5)
    assert [e["outbox_id"] for e in got] == [1, 2] and got[1]["attempts"] == 1
    assert rec.last.statements[0][1] == (10.0, 5, 10.0)
    store.outbox_mark_sent(1)
    store.outbox_fail(2, 20.0, dead=True)
    assert store.outbox_sweep(100.0, 60.0) == 1
    assert rec.last.statements[0][1] == (40.0,)


def test_dump_reads_every_table_and_the_outbox(store, rec):
    rec.when("FROM outbox", Result(rows=[{"outbox_id": 1, "payload": {"to": "q"}}]))
    out = store.dump()
    tables = [s for s in (c.statements[0][0] for c in rec.connections)]
    assert [t.split()[-1] for t in tables[:6]] == [
        "runs",
        "steps",
        "waits",
        "signals",
        "timers",
        "leases",
    ]
    assert out[-1] == {"to": "q", "outbox_id": 1}
