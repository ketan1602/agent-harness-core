import threading

import pytest

from harness_core.kernel.approvals import ApprovalRefused, InMemoryApprovals
from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.loop import Limits
from harness_core.kernel.subagents import (
    WORKERS_ENV,
    ChildApprovals,
    LockedApprovals,
    SubagentSpec,
    spawn_many,
)
from harness_core.kernel.subagents.concurrent import resolve_workers
from tests.kernel.subagents.conc_helpers import (
    CountingProvider,
    KeyedProvider,
    RecordingLedger,
    SafeTool,
    make_parent,
    run_bounded,
    run_threads,
)

CALL = ToolCall(id="c1", name="echo", arguments={"a": 1})


class RacyApprovals(InMemoryApprovals):
    """Checks, pauses at a barrier, then writes: two unsynchronised callers both get True."""

    def __init__(self, patience):
        super().__init__()
        self._gate = threading.Barrier(2, timeout=patience)

    def consume(self, request_id, call):
        granted = self.status(request_id).status == "granted"
        try:
            self._gate.wait()
        except threading.BrokenBarrierError:
            pass  # the other caller was kept out by a lock: nobody else is in here
        if not granted:
            return False
        req = self._reqs[request_id]
        self._reqs[request_id] = req.model_copy(update={"status": "consumed"})
        return True


def granted_request(store):
    req = store.request("p1", CALL, "agent")
    store.decide(req.id, "human", True)
    return req


def test_control_unlocked_store_lets_two_racers_consume_one_grant():
    store = RacyApprovals(patience=WAIT_SHORT)
    req = granted_request(store)
    got = run_threads([lambda: store.consume(req.id, CALL)] * 2)
    assert got == [True, True]  # the hazard the lock is there to remove


def test_two_children_racing_on_one_approval_cannot_both_consume_it():
    store = LockedApprovals(RacyApprovals(patience=0.03))
    req = granted_request(store)
    children = [ChildApprovals(store), ChildApprovals(store)]
    got = run_threads([lambda c=c: c.consume(req.id, CALL) for c in children])
    assert sorted(got) == [False, True]


def test_parent_grant_does_not_transfer_and_children_cannot_decide():
    echo = SafeTool("echo")
    p = make_parent(KeyedProvider(default=_call_echo()), echo, ask=("echo",))
    granted = granted_request(p.approvals)
    specs = [(SubagentSpec(n, n, tools=("echo",), limits=Limits(max_steps=3)), "t") for n in "ab"]
    res = run_bounded(spawn_many, p, specs)
    assert [r.status for r in res] == ["awaiting_approval"] * 2 and echo.runs == 0
    ids = {r.approval_request_id for r in res}
    assert len(ids) == 2 and granted.id not in ids
    assert p.approvals.status(granted.id).status == "granted"  # untouched, not consumed
    with pytest.raises(ApprovalRefused):
        ChildApprovals(LockedApprovals(p.approvals)).decide(granted.id, "x", True)


def test_sum_of_consumption_never_exceeds_the_parents_remainder():
    for i in range(50):
        parent = {
            "limits": Limits(max_steps=12, max_cost=12.0, max_tokens=44, max_wall_seconds=1e6),
            "used_steps": 4,
            "used_cost": 1.0,
            "used_tokens": 4,
        }
        lg = RecordingLedger(make_parent(None, **parent))
        want = Limits(max_steps=3, max_cost=3.0, max_tokens=6, max_wall_seconds=1e5)
        specs = [
            (SubagentSpec(f"c{k}", f"c{k}", tools=("echo",), limits=want), "t") for k in range(8)
        ]
        res = run_bounded(
            spawn_many,
            make_parent(CountingProvider(), **parent),
            specs,
            ledger=lg,
            max_workers=1 + i % 8,
        )
        assert sum(r.steps for r in res) <= 8
        assert sum(r.cost for r in res) <= 11.0
        assert sum(r.tokens for r in res) <= 40
        assert sum(g.max_steps for g in lg.granted) == 8  # 3 + 3 + 2, the rest refused
        assert [r.status for r in res].count("refused") == 5
        assert lg.consumed().steps == sum(r.steps for r in res)


def test_worker_count_defaults_and_environment(monkeypatch):
    monkeypatch.delenv(WORKERS_ENV, raising=False)
    assert resolve_workers(None, 10) == 4 and resolve_workers(None, 2) == 2
    monkeypatch.setenv(WORKERS_ENV, "7")
    assert resolve_workers(None, 10) == 7 and resolve_workers(None, 3) == 3
    assert resolve_workers(2, 10) == 2  # an explicit argument wins over the environment


@pytest.mark.parametrize("raw", ["0", "-3", "abc", "", "2.5"])
def test_bad_worker_environment_is_loud_and_names_the_variable(monkeypatch, raw):
    monkeypatch.setenv(WORKERS_ENV, raw)
    provider = KeyedProvider()
    with pytest.raises(ValueError, match=WORKERS_ENV):
        spawn_many(make_parent(provider), [(SubagentSpec("a", "a"), "t")])
    assert provider.seen == {}


def test_bad_max_workers_argument_names_the_argument():
    with pytest.raises(ValueError, match="max_workers"):
        resolve_workers(0, 3)


def test_one_worker_runs_children_one_at_a_time():
    provider = CountingProvider(pause=0.002)
    specs = [(SubagentSpec(n, n, tools=("echo",), limits=Limits(max_steps=2)), "t") for n in "abc"]
    res = run_bounded(spawn_many, make_parent(provider), specs, max_workers=1)
    assert provider.peak == 1 and len(res) == 3


def _call_echo():
    from tests.kernel.subagents.conc_helpers import call

    return call("echo", 0.0, a=1)


WAIT_SHORT = 1.0
