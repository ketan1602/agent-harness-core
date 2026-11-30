import pytest

from harness_core.kernel.loop import FileCheckpointStore, Limits, StuckDetector, fork_run
from harness_core.kernel.trace import InMemoryTelemetry

from .helpers import FINAL, FakeTool, Registry, ScriptedProvider, build_loop, call_reply


def test_round_trip_and_latest_sorts_numerically(tmp_path):
    store = FileCheckpointStore(tmp_path)
    assert store.latest("r1") is None
    for n in (2, 10, 9):
        store.put(f"r1/state/{n}", {"n": n})
    assert store.latest("r1") == "r1/state/10" and store.get("r1/state/9") == {"n": 9}


@pytest.mark.parametrize("key", ["../x", "a/../b", "/abs", "a//b", ".hidden"])
def test_keys_cannot_escape_root(tmp_path, key):
    with pytest.raises(ValueError):
        FileCheckpointStore(tmp_path).put(key, {})


def test_resume_across_a_new_store_instance_and_fork(tmp_path):
    tool = FakeTool()
    first = build_loop(
        ScriptedProvider(*[call_reply(args={"i": i}) for i in range(5)]),
        Registry(tool),
        InMemoryTelemetry(),
        allow=["echo"],
        limits=Limits(max_steps=2),
        stuck=StuckDetector(threshold=99),
        checkpoints=FileCheckpointStore(tmp_path),
    )
    assert first.run("task", run_id="rf").stop_reason == "max_steps"
    store = FileCheckpointStore(tmp_path)  # a fresh instance: state came from disk
    ref = fork_run(store, store.latest("rf"), "rf2")
    second = build_loop(
        ScriptedProvider(FINAL),
        Registry(tool),
        InMemoryTelemetry(),
        allow=["echo"],
        checkpoints=store,
    )
    done = second.resume_from(ref)
    assert done.succeeded and done.run_id == "rf2" and done.messages[0]["content"] == "task"
