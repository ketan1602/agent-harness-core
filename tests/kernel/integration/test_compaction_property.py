"""Property tests: compaction invariants over random histories, and checkpoint round trips."""

import random

from harness_core.kernel.context import Compactor
from harness_core.kernel.loop import FileCheckpointStore


def _random_history(rng):
    msgs = [{"role": "user", "content": "GOAL " + "g" * rng.randint(1, 50)}]
    ids = []
    for i in range(rng.randint(0, 20)):
        n = rng.randint(1, 3)  # parallel calls in one assistant message
        calls = [{"id": f"c{i}_{j}", "name": "t", "arguments": {"i": i, "j": j}} for j in range(n)]
        msgs.append({"role": "assistant", "content": "", "tool_calls": calls})
        for c in calls[: n if rng.random() < 0.9 else n - 1]:  # the last result may be outstanding
            body = "x" * rng.randint(0, 900)
            msgs.append(
                {"role": "tool", "tool_call_id": c["id"], "content": body, "is_error": False}
            )
            ids.append(c["id"])
        if rng.random() < 0.3:
            msgs.append({"role": "user", "content": "nudge " * rng.randint(1, 20)})
    return msgs, ids


def test_property_compaction_invariants_over_random_histories():
    rng = random.Random(20260101)
    for _ in range(300):
        msgs, ids = _random_history(rng)
        keep = {i for i in ids if rng.random() < 0.3}  # protected = pending/granted approval calls
        before = [dict(m) for m in msgs]
        c = Compactor(threshold_tokens=rng.randint(0, 600), keep_recent=rng.randint(0, 4))
        c.compact(msgs, keep)
        assert len(msgs) == len(before) and msgs[0] == before[0]  # goal kept
        assert [m.get("tool_calls") for m in msgs] == [m.get("tool_calls") for m in before]
        assert [m.get("tool_call_id") for m in msgs] == [m.get("tool_call_id") for m in before]
        assert [m["role"] for m in msgs] == [m["role"] for m in before]
        for old, new in zip(before, msgs, strict=True):
            if old.get("tool_call_id") in keep or old["role"] != "tool":
                assert new == old  # protected results and non-tool messages untouched
        called = {c_["id"] for m in msgs for c_ in m.get("tool_calls") or ()}
        assert all(m["tool_call_id"] in called for m in msgs if m["role"] == "tool")
        again = [dict(m) for m in msgs]
        assert c.compact(msgs, keep).stubbed == 0 and msgs == again  # idempotent


def test_property_checkpoint_survives_compaction_round_trip(tmp_path):
    rng = random.Random(5)
    store = FileCheckpointStore(tmp_path)
    for k in range(40):
        msgs, _ = _random_history(rng)
        Compactor(threshold_tokens=rng.randint(0, 300), keep_recent=1).compact(msgs)
        store.put(f"p{k}/messages/1", {"messages": msgs})
        assert store.get(f"p{k}/messages/1")["messages"] == msgs
