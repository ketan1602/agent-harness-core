"""Determinism, hit shape, and that a hit never carries the matched text or the arguments."""

import dataclasses

import pytest
import structlog

from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.loop.executor import ToolExecutor
from harness_core.kernel.loop.tracer import Tracer
from harness_core.kernel.policy import Dangerous, Hardline, TierPolicy
from harness_core.kernel.trace import InMemoryTelemetry

from .helpers import SHELL, SQL, AllowAll, Registry, shell, shell_str, sql

MARK = "ZZ-MARKER-8431"
LEAKY = [
    (shell("rm", "-rf", "/", MARK), SHELL),
    (shell_str(f"echo {MARK}; rm -rf /"), SHELL),
    (sql(f"SELECT '{MARK}'; DROP DATABASE {MARK}"), SQL),
]


@pytest.mark.parametrize(("call", "tool"), LEAKY)
def test_hit_is_deterministic(call, tool):
    first = Hardline().check(call, tool)
    assert first is not None
    assert all(Hardline().check(call, tool) == first for _ in range(25))
    assert hash(first) == hash(Hardline().check(call, tool))


@pytest.mark.parametrize(("call", "tool"), LEAKY)
def test_hit_never_carries_text(call, tool):
    hit = Hardline().check(call, tool)
    assert {f.name for f in dataclasses.fields(hit)} == {"rule_id", "category"}
    assert MARK not in repr(hit) + str(hit) + str(dataclasses.asdict(hit))
    danger = Dangerous().check(call, tool)
    assert danger is not None and MARK not in repr(danger)


@pytest.mark.parametrize(("call", "tool"), LEAKY)
def test_refusal_never_leaks_text_to_result_trace_or_log(call, tool):
    tel = InMemoryTelemetry()
    execu = ToolExecutor(Registry(tool), AllowAll(), Tracer(tel, "r1", lambda: 0.0))
    with structlog.testing.capture_logs() as logs:
        out = execu.execute(call)
    assert out.decision == "deny" and tool.runs == []
    assert out.result.error.startswith("denied: hardline ")
    assert MARK not in str(out) + str(tel.events) + str(logs)
    refused = [e for e in tel.events if e.kind == "hardline_denied"]
    assert len(refused) == 1 and set(refused[0].fields) == {"rule_id", "category"}


def test_hit_is_frozen():
    hit = Hardline().check(shell("rm", "-rf", "/"), SHELL)
    with pytest.raises(dataclasses.FrozenInstanceError):
        hit.rule_id = "other"


def test_a_call_that_is_not_hardline_returns_none():
    assert Hardline().check(ToolCall(id="c", name="read_file", arguments={"path": "a"})) is None


def test_unknown_declared_surface_is_loud():
    from .helpers import Probe

    with pytest.raises(ValueError, match="unknown surface"):
        Hardline().check(shell("ls"), Probe("shell", "ruby"))


def test_tier_policy_decision_is_deterministic():
    policy = TierPolicy(allow=["shell"])
    risk = SHELL.risk
    assert {policy.decide(shell("rm", "-rf", "/"), risk) for _ in range(10)} == {"deny"}
