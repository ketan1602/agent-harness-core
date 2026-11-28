"""YoloPolicy: off by default, exact HARNESS_YOLO=1, ask->allow only, every bypass audited."""

import pytest
import structlog

from harness_core.kernel.approvals import YoloPolicy
from harness_core.kernel.contracts import RiskTier, ToolCall
from harness_core.kernel.loop import StuckDetector, build_loop
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FINAL, FakeTool, Registry, ScriptedProvider, call_reply


class Fixed:
    def __init__(self, decision):
        self.decision = decision

    def decide(self, call, risk):
        return self.decision


def call(name="t"):
    return ToolCall(id="c1", name=name, arguments={"secret": "sk-abcdef123456"})


@pytest.fixture(autouse=True)
def _no_ambient_yolo(monkeypatch):
    monkeypatch.delenv("HARNESS_YOLO", raising=False)


def test_off_by_default_ask_stays_ask():
    assert YoloPolicy(Fixed("ask")).decide(call(), RiskTier.READ) == "ask"


@pytest.mark.parametrize("value", ["true", "TRUE", "yes", "on", "y", "0", "", " 1", "1 ", "01"])
def test_only_the_exact_value_one_enables_it(monkeypatch, value):
    monkeypatch.setenv("HARNESS_YOLO", value)
    assert YoloPolicy(Fixed("ask")).decide(call(), RiskTier.READ) == "ask"


def test_exact_value_one_enables_it(monkeypatch):
    monkeypatch.setenv("HARNESS_YOLO", "1")
    assert YoloPolicy(Fixed("ask")).decide(call(), RiskTier.READ) == "allow"


def test_explicit_argument_beats_the_environment(monkeypatch):
    assert YoloPolicy(Fixed("ask"), enabled=True).decide(call(), RiskTier.READ) == "allow"
    monkeypatch.setenv("HARNESS_YOLO", "1")
    assert YoloPolicy(Fixed("ask"), enabled=False).decide(call(), RiskTier.READ) == "ask"


def test_a_non_bool_enabled_is_a_loud_error():
    with pytest.raises(TypeError):
        YoloPolicy(Fixed("ask"), enabled="yes")


@pytest.mark.parametrize("decision", ["deny", "allow"])
def test_deny_and_allow_are_never_changed(decision):
    tel = InMemoryTelemetry()
    policy = YoloPolicy(Fixed(decision), enabled=True, telemetry=tel)
    assert policy.decide(call(), RiskTier.IRREVERSIBLE_WRITE) == decision
    assert tel.events == []


def test_bypass_is_logged_at_warning_and_evented_with_tool_and_risk_only():
    tel = InMemoryTelemetry()
    policy = YoloPolicy(Fixed("ask"), enabled=True, telemetry=tel)
    with structlog.testing.capture_logs() as logs:
        assert policy.decide(call("drop"), RiskTier.REVERSIBLE_WRITE) == "allow"
    (event,) = tel.events
    assert event.kind == "approval.yolo_bypass"
    assert event.fields == {"tool": "drop", "risk": "reversible_write"}
    assert tel.counters["approval_yolo_bypass"] == 1
    bypass = [e for e in logs if e["event"] == "yolo_bypass"]
    assert bypass and bypass[0]["log_level"] == "warning" and "sk-abcdef" not in repr(logs)


def test_bypass_without_telemetry_still_logs():
    with structlog.testing.capture_logs() as logs:
        YoloPolicy(Fixed("ask"), enabled=True).decide(call(), RiskTier.READ)
    assert any(e["event"] == "yolo_bypass" for e in logs)


def test_a_failing_telemetry_sink_fails_closed():
    class Broken(InMemoryTelemetry):
        def emit(self, event):
            raise OSError("sink down")

    policy = YoloPolicy(Fixed("ask"), enabled=True, telemetry=Broken())
    with pytest.raises(OSError):
        policy.decide(call(), RiskTier.READ)


def loop_with(risk, tel, reply):
    tool = FakeTool("t")
    tool.risk = risk
    policy = YoloPolicy(TierPolicy(ask=["t"]), enabled=True, telemetry=tel)
    loop = build_loop(
        ScriptedProvider(reply, FINAL),
        Registry(tool),
        tel,
        policy=policy,
        stuck=StuckDetector(threshold=99),
    )
    return loop, tool


def test_in_the_loop_yolo_runs_an_ask_call_without_prompting():
    tel = InMemoryTelemetry()
    loop, tool = loop_with(RiskTier.REVERSIBLE_WRITE, tel, call_reply("t", {}))
    assert loop.run("go").status == "completed" and tool.runs == 1


def test_in_the_loop_the_irreversible_floor_still_demands_approval():
    tel = InMemoryTelemetry()
    loop, tool = loop_with(RiskTier.IRREVERSIBLE_WRITE, tel, call_reply("t", {}))
    res = loop.run("go")
    assert res.status == "awaiting_approval" and tool.runs == 0


def test_in_the_loop_a_deny_rule_is_not_lifted():
    tel = InMemoryTelemetry()
    tool = FakeTool("t")
    policy = YoloPolicy(TierPolicy(deny=["t"]), enabled=True, telemetry=tel)
    loop = build_loop(
        ScriptedProvider(call_reply("t", {}), FINAL), Registry(tool), tel, policy=policy
    )
    assert loop.run("go").status == "completed" and tool.runs == 0
    assert not [e for e in tel.events if e.kind == "approval.yolo_bypass"]
