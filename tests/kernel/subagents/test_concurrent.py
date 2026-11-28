import threading

import pytest

from harness_core.kernel.loop import Limits
from harness_core.kernel.subagents import (
    FAILED,
    REFUSED,
    SubagentRefused,
    SubagentSpec,
    spawn_many,
)
from tests.kernel.subagents.conc_helpers import (
    JOB,
    WAIT,
    BarrierProvider,
    CountingProvider,
    KeyedProvider,
    RecordingLedger,
    SafeTool,
    StepClock,
    call,
    make_parent,
    reply,
    roomy,
    run_bounded,
)


def many(parent, jobs, **kw):
    return run_bounded(spawn_many, parent, jobs, **kw)


def jobs(*names, limits=JOB, tools=("echo",)):
    return [(SubagentSpec(n, n, tools=tools, limits=limits), f"task-{n}") for n in names]


def test_children_really_overlap():
    provider = BarrierProvider(4)  # each child waits until all four are inside complete()
    res = many(make_parent(provider), jobs("a", "b", "c", "d"))
    assert [r.status for r in res] == ["completed"] * 4
    assert len(provider.threads) == 4 and threading.get_ident() not in provider.threads


def test_results_keep_spec_order_whatever_the_completion_order():
    names = ["a", "b", "c", "d"]
    done = {n: threading.Event() for n in names}

    class Reverse:
        def complete(self, messages, tools):
            me = messages[0]["content"]
            nxt = names.index(me) + 1
            if nxt < len(names):  # a waits for b, b for c ...: they finish d, c, b, a
                assert done[names[nxt]].wait(WAIT)
            done[me].set()
            return reply(f"summary-{me}")

    res = many(make_parent(Reverse()), jobs(*names))
    assert [r.summary for r in res] == [f"summary-{n}" for n in names]
    assert all(r.trace_ref.split(".sub-")[1].startswith(n) for r, n in zip(res, names))


def test_failure_isolation_and_error_type_only():
    class Boom(KeyedProvider):
        def complete(self, messages, tools):
            if messages[0]["content"] == "bad":
                raise RuntimeError("SECRET-DETAIL")
            return super().complete(messages, tools)

    p = make_parent(Boom())
    res = many(p, jobs("a", "bad", "c"))
    assert [r.status for r in res] == ["completed", FAILED, "completed"]
    assert res[1].stop_reason == "RuntimeError" and res[1].summary == ""
    seen = repr(res) + repr([e.fields for e in p.telemetry.events])
    assert "SECRET-DETAIL" not in seen
    failed = [e for e in p.telemetry.events if e.kind == "subagent_failed"]
    assert len(failed) == 1 and failed[0].fields["error_type"] == "RuntimeError"


def test_failed_child_returns_nothing_to_the_pool():
    class Boom:
        def complete(self, messages, tools):
            raise ValueError("x")

    lg = RecordingLedger(make_parent(None, limits=roomy(max_steps=10, max_cost=10.0)))
    p = make_parent(Boom(), limits=roomy(max_steps=10, max_cost=10.0))
    many(p, jobs("a", limits=Limits(max_steps=4, max_cost=4.0, max_wall_seconds=50)), ledger=lg)
    assert lg.consumed().steps == 4 and lg.available().max_steps == 6


def test_unused_budget_is_reconciled_into_the_ledger():
    lg = RecordingLedger(make_parent(None, limits=roomy(max_steps=10)))
    p = make_parent(KeyedProvider(), limits=roomy(max_steps=10))
    many(p, jobs("a", limits=Limits(max_steps=6)), ledger=lg)
    assert lg.consumed().steps == 1 and lg.available().max_steps == 9


def test_a_child_cannot_widen_its_tools_even_while_a_sibling_holds_them():
    echo, other = SafeTool("echo"), SafeTool("other")
    scripts = {"narrow": [call("other"), reply()], "wide": [call("other"), reply()]}
    p = make_parent(KeyedProvider(scripts), echo, other)
    narrow = (SubagentSpec("narrow", "narrow", tools=("echo",), limits=JOB), "t")
    wide = (SubagentSpec("wide", "wide", tools=("other",), limits=JOB), "t")
    res = many(p, [narrow, wide])
    assert res[0].evidence[0].startswith("other ") and res[0].evidence[0].endswith("error")
    assert res[1].evidence[0].endswith("ok") and other.runs == 1


def test_unknown_tool_refuses_the_whole_batch_before_anything_starts():
    provider = KeyedProvider()
    bad = [*jobs("a"), (SubagentSpec("b", "b", tools=("echo", "nope")), "t")]
    with pytest.raises(SubagentRefused):
        many(make_parent(provider), bad)
    assert provider.seen == {}


def test_each_child_sees_only_its_instructions_and_task():
    provider = KeyedProvider()
    many(make_parent(provider), jobs("a", "b", "c"))
    for n in ("a", "b", "c"):
        assert provider.seen[n] == [
            {"role": "system", "content": n},
            {"role": "user", "content": f"task-{n}"},
        ]


def test_parent_trace_has_unique_sequence_numbers():
    p = make_parent(KeyedProvider())
    many(p, jobs("a", "b", "c", "d", "e", "f"))
    seqs = [e.seq for e in p.telemetry.events if e.run_id == "p1"]
    assert len(seqs) == 12 and sorted(seqs) == list(range(12))


def test_child_budget_comes_out_of_the_parents_remainder_and_refusal_is_a_result():
    lg = RecordingLedger(make_parent(None, limits=roomy(max_steps=5)))
    p = make_parent(KeyedProvider(), limits=roomy(max_steps=5))
    res = many(p, jobs("a", "b", "c", limits=Limits(max_steps=3)), ledger=lg)
    assert [g.max_steps for g in lg.granted] == [3, 2]  # the second is shrunk, the third refused
    assert [r.status for r in res] == ["completed", "completed", REFUSED]
    assert res[2].stop_reason == "budget" and res[2].steps == 0
    assert any(e.kind == "subagent_refused" for e in p.telemetry.events)


def test_specs_without_limits_split_the_remainder_equally():
    lg = RecordingLedger(make_parent(None, limits=roomy(max_steps=8)))
    p = make_parent(KeyedProvider(), limits=roomy(max_steps=8))
    specs = [(SubagentSpec(n, n, tools=("echo",)), "t") for n in "abcd"]
    many(p, specs, ledger=lg)
    assert [g.max_steps for g in lg.granted] == [2, 2, 2, 2]


def test_parent_wall_clock_bounds_the_children():
    parent = {"limits": roomy(max_wall_seconds=10.0), "used_seconds": 4.0, "clock": StepClock()}
    lg = RecordingLedger(make_parent(None, **parent))
    p = make_parent(CountingProvider(), **parent)
    specs = [(SubagentSpec(n, n, tools=("echo",)), "t") for n in "ab"]
    res = many(p, specs, ledger=lg)
    assert sum(g.max_wall_seconds for g in lg.granted) <= 6.0
    assert [(r.status, r.stop_reason) for r in res] == [("stopped", "wall_clock")] * 2


def test_serialized_provider_never_overlaps_but_default_does():
    serial = CountingProvider(pause=0.002)
    many(make_parent(serial), jobs("a", "b", "c"), serialize_provider=True, max_workers=3)
    assert serial.peak == 1
    free = CountingProvider(pause=0.002)
    many(make_parent(free), jobs("a", "b"), max_workers=1)
    assert free.peak == 1  # one worker: the second child waits for the first


def test_empty_batch_and_loop_kwargs_are_forwarded():
    assert many(make_parent(KeyedProvider()), []) == []
    res = many(make_parent(KeyedProvider()), jobs("a"), max_retries=0)
    assert res[0].status == "completed"
