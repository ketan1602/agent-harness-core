import pytest

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.loop import StuckDetector, build_loop
from harness_core.kernel.trace import InMemoryTelemetry, replay
from harness_core.kernel.trace.playback import ReplayMismatch, load_store, replay_parts
from harness_core.kernel.trace.recorder import (
    ENV_FLAG,
    RecordingProvider,
    RecordingRegistry,
    ToolResultRecorder,
)
from tests.kernel.loop.helpers import FINAL, FakeTool, Registry, ScriptedProvider, call_reply

NO_STUCK = StuckDetector(threshold=99)


class Boom:
    """Stands in for the live model or live tool: any use is a test failure."""

    name, risk, idempotent = "echo", RiskTier.READ, True

    def __init__(self):
        self.used = 0

    def complete(self, messages, tools):
        self.used += 1
        raise AssertionError("live model called")

    def run(self, arguments):
        self.used += 1
        raise AssertionError("live tool called")


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV_FLAG, "1")
    return tmp_path / "recorded.jsonl"


def record(store, tools, replies, **kw):
    tel, rec, live = (
        InMemoryTelemetry(),
        ToolResultRecorder(store, "run1"),
        ScriptedProvider(*replies),
    )
    loop = build_loop(
        RecordingProvider(live, rec),
        RecordingRegistry(Registry(*tools), rec),
        tel,
        allow=["echo", "drop"],
        stuck=NO_STUCK,
        **kw,
    )
    res = loop.run("task", run_id="run1")
    res.live_provider = live
    return res, tel


def play(store, **kw):
    provider, registry = replay_parts(load_store(store))
    tel = InMemoryTelemetry()
    loop = build_loop(provider, registry, tel, allow=["echo", "drop"], stuck=NO_STUCK, **kw)
    return loop.run("task", run_id="run1"), tel


def test_replay_reproduces_trajectory_without_model_or_live_tool(store):
    tool = FakeTool(content="alpha")
    res, tel = record(store, [tool], [call_reply(args={"i": 1}), call_reply(args={"i": 2}), FINAL])
    model_calls, live = res.live_provider.calls, Boom()
    tool.run, res.live_provider.complete = live.run, live.complete  # any live use now raises
    res2, tel2 = play(store)
    a, b = replay(tel.events), replay(tel2.events)
    assert (a.calls, a.status, a.stop_reason, a.steps) == (
        b.calls,
        b.status,
        b.stop_reason,
        b.steps,
    )
    assert len(a.calls) == 2
    assert res2.tools_called == res.tools_called and res2.cost == res.cost
    assert live.used == 0 and tool.runs == 2 and res.live_provider.calls == model_calls == 3


def test_replay_is_deterministic_across_repeats(store):
    record(store, [FakeTool(content="alpha")], [call_reply(args={"i": 1}), FINAL])
    first, second = (replay(play(store)[1].events) for _ in range(2))
    assert first.calls == second.calls and first.steps == second.steps


def test_replay_covers_denied_and_awaiting_approval_calls(store):
    drop = FakeTool("drop")
    drop.risk = RiskTier.IRREVERSIBLE_WRITE
    res, tel = record(
        store, [FakeTool(), drop], [call_reply("unlisted"), call_reply("drop", {"t": 1})]
    )
    res2, tel2 = play(store)
    assert res.status == res2.status == "awaiting_approval"
    assert replay(tel.events).calls == replay(tel2.events).calls and drop.runs == 0


def test_replay_reproduces_retryable_failure_and_attempts(store):
    res, tel = record(store, [FakeTool(fail=True)], [call_reply(args={"n": 1}), FINAL])
    res2, tel2 = play(store)
    assert replay(tel.events).calls == replay(tel2.events).calls
    assert res2.tool_attempts == res.tool_attempts == 3


def test_replay_provider_is_exhausted_loudly_and_mismatch_is_loud(store):
    record(store, [FakeTool()], [call_reply(args={"i": 1}), FINAL])
    provider, registry = replay_parts(load_store(store))
    with pytest.raises(ReplayMismatch):
        registry.get("echo").run({"i": 999})
    provider.complete([], [])
    provider.complete([], [])
    with pytest.raises(ReplayMismatch):
        provider.complete([], [])


def test_store_is_redacted_and_off_by_default(store, monkeypatch):
    record(store, [FakeTool(content="token=sk-SECRETVALUE99")], [call_reply(), FINAL])
    assert "sk-SECRETVALUE99" not in store.read_text()
    monkeypatch.delenv(ENV_FLAG)
    with pytest.raises(RuntimeError, match=ENV_FLAG):
        ToolResultRecorder(store, "run1")


def test_store_holds_no_message_text(store):
    reply = {**call_reply(), "content": "PRIVATE-REASONING"}
    record(store, [FakeTool()], [reply, {**FINAL, "content": "PRIVATE-FINAL"}])
    assert "PRIVATE" not in store.read_text()
    assert "task" not in store.read_text().replace("tool_calls", "")


def test_record_env_flag_is_generic():
    assert ENV_FLAG == "HARNESS_EVAL_RECORD"
