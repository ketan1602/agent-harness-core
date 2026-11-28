import random

from harness_core.kernel.context import Compactor, Context, estimate_tokens


def history(n, size=400, protected=()):
    msgs = [{"role": "user", "content": "GOAL: fix the bug"}]
    for i in range(n):
        msgs.append(
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"id": f"c{i}", "name": "t", "arguments": {"i": i}}],
            }
        )
        msgs.append(
            {"role": "tool", "tool_call_id": f"c{i}", "content": "x" * size, "is_error": False}
        )
    return msgs


def test_old_results_stubbed_recent_kept_and_pairs_intact():
    msgs = history(10)
    stats = Compactor(threshold_tokens=300, keep_recent=2).compact(msgs)
    tools = [m for m in msgs if m["role"] == "tool"]
    assert stats.stubbed > 0 and stats.after_tokens < stats.before_tokens and len(msgs) == 21
    assert "call_id=c0 args_hash=" in tools[0]["content"] and tools[-1]["content"] == "x" * 400
    assert [m["tool_call_id"] for m in tools] == [f"c{i}" for i in range(10)]


def test_deterministic_and_idempotent():
    a, b = history(8), history(8)
    c = Compactor(threshold_tokens=200)
    c.compact(a), c.compact(b)
    assert a == b and c.compact(a).stubbed == 0


def test_protected_results_survive():
    msgs = history(8)
    Compactor(threshold_tokens=50, keep_recent=1).compact(msgs, protected_ids={"c1"})
    assert msgs[4]["content"] == "x" * 400 and msgs[2]["content"].startswith("[tool result elided")


def test_property_random_histories():
    rng = random.Random(7)
    for _ in range(50):
        msgs = history(rng.randint(1, 15), size=rng.randint(10, 800))
        keep = {f"c{i}" for i in range(15) if rng.random() < 0.3}
        before = [dict(m) for m in msgs]
        Compactor(threshold_tokens=rng.randint(10, 500), keep_recent=rng.randint(0, 3)).compact(
            msgs, keep
        )
        assert msgs[0] == before[0] and len(msgs) == len(before)
        for old, new in zip(before, msgs):
            assert (
                new["role"] == old["role"]
                and new.get("tool_call_id") == old.get("tool_call_id")
                and new.get("tool_calls") == old.get("tool_calls")
            )
            if old.get("tool_call_id") in keep:
                assert new == old


def test_context_view_and_summarizer_hook():
    ctx = Context(
        history(6),
        Compactor(threshold_tokens=100, keep_recent=1, summarizer=lambda t: "short"),
        pending={"c5"},
    )
    ctx.compact()
    assert (
        ctx.has_goal
        and ctx.has_pending_approvals
        and "summary=short" in ctx.messages()[2]["content"]
        and estimate_tokens(ctx.messages()) > 0
    )
