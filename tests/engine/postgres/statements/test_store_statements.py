"""Store statements, fencing and transaction logic (runs, steps, events) on a fake connection.

No server is involved: see fakes.py for what this does and does not prove.
"""

from dataclasses import replace

import pytest

from harness_core.engine.errors import ContentRejected, DuplicateRun, StaleEpoch
from harness_core.engine.models import Signal
from tests.engine.postgres.fakes import Result
from tests.engine.postgres.statements.conftest import RUN, STEP


def test_every_call_is_one_connection_and_one_transaction(store, rec):
    store.get_run("r1")
    store.put_step(STEP)
    store.put_signal(Signal("s", "r1", "n"))
    assert len(rec.connections) == 3
    assert all(c.committed and not c.rolled_back for c in rec.connections)


def test_fenced_step_write_locks_the_run_row_before_the_upsert(store, rec):
    rec.when("FOR SHARE", Result(rows=[{"?column?": 1}]))
    store.put_step(STEP, epoch=3)
    first, second = rec.sql()
    assert "FROM runs" in first and "epoch = %s" in first and "state = 'running'" in first
    assert first.endswith("FOR SHARE") and second.startswith("INSERT INTO steps")
    assert rec.last.statements[0][1] == ("r1", 3)


def test_fenced_step_write_with_stale_epoch_writes_nothing(store, rec):
    rec.when("FOR SHARE", Result(rows=[]))
    with pytest.raises(StaleEpoch):
        store.put_step(STEP, epoch=3)
    assert len(rec.sql()) == 1 and rec.last.rolled_back


def test_unfenced_step_write_is_a_single_upsert(store, rec):
    store.put_step(STEP)
    assert len(rec.sql()) == 1 and "ON CONFLICT (run_id, seq) DO UPDATE" in rec.sql()[0]


def test_step_and_usage_commit_together_and_stale_skips_the_step(store, rec):
    store.put_step_and_run(STEP, RUN, epoch=4)
    usage, upsert = rec.sql()
    assert usage.startswith("UPDATE runs SET usage_steps") and "state = 'running'" in usage
    assert rec.last.statements[0][1] == (1, 5, 0.5, 2.0, "r1", 4)
    assert upsert.startswith("INSERT INTO steps") and rec.last.committed
    rec.when("UPDATE runs SET usage_steps", Result(rowcount=0))
    with pytest.raises(StaleEpoch):
        store.put_step_and_run(STEP, RUN, epoch=3)
    assert len(rec.sql()) == 1 and rec.last.rolled_back


def test_fenced_put_run_never_writes_usage_and_carries_the_fence(store, rec):
    store.put_run(replace(RUN, state="queued", epoch=5), epoch=4)
    sql, params = rec.last.statements[0]
    assert sql.startswith("UPDATE runs SET state = %(state)s, reason = %(reason)s, epoch")
    assert "usage" not in sql and "epoch = %(fence)s AND state = 'running'" in sql
    assert params["fence"] == 4 and params["epoch"] == 5


def test_fenced_put_run_stale_rejects_and_skips_the_event(store, rec):
    rec.when("UPDATE runs SET state", Result(rowcount=0))
    with pytest.raises(StaleEpoch):
        store.put_run(RUN, epoch=1, event={"to": "x"})
    assert len(rec.sql()) == 1 and rec.last.rolled_back


def test_event_is_written_on_the_same_connection_after_the_run(store, rec):
    rec.when("INSERT INTO outbox", Result(rows=[{"outbox_id": 7}]))
    store.put_run(RUN, epoch=0, event={"to": "x"})
    assert [s.split()[0] for s in rec.sql()] == ["UPDATE", "INSERT"]
    assert len(rec.connections) == 1 and rec.last.committed


def test_content_like_event_is_rejected_and_rolls_back_the_run_write(store, rec):
    with pytest.raises(ContentRejected):
        store.put_run(RUN, epoch=0, event={"prompt": "write me"})
    assert rec.last.rolled_back and all("outbox" not in s for s in rec.sql())
    with pytest.raises(ContentRejected):
        store.outbox_add({"note": "sk-abcdefgh12345"})


def test_unfenced_put_run_is_an_upsert_and_unique_violation_is_a_duplicate(store, rec):
    from psycopg.errors import UniqueViolation

    store.put_run(RUN)
    assert "ON CONFLICT (run_id) DO UPDATE" in rec.sql()[0]
    rec.when("INSERT INTO runs", UniqueViolation("dup"))
    with pytest.raises(DuplicateRun, match="o1/None"):
        store.put_run(RUN)
    assert rec.last.rolled_back


def test_other_database_errors_are_not_swallowed(store, rec):
    rec.when("INSERT INTO runs", RuntimeError("boom"))
    with pytest.raises(RuntimeError, match="boom"):
        store.put_run(RUN)
