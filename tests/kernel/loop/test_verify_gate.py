from types import SimpleNamespace

import pytest

from harness_core.kernel.loop import Limits, VerifyGate
from harness_core.kernel.trace import InMemoryTelemetry

from .helpers import FINAL, FakeTool, Registry, ScriptedProvider, build_loop, call_reply


class Sandbox:
    """Exit codes in order; the last repeats."""

    def __init__(self, *codes, out="FAILED test_x"):
        self.codes, self.out, self.cmds = list(codes), out, []

    def run_command(self, cmd):
        self.cmds.append(cmd)
        code = self.codes[min(len(self.cmds) - 1, len(self.codes) - 1)]
        return SimpleNamespace(exit_code=code, stdout=self.out, stderr="")


def _run(sandbox, provider, retries=2, **kw):
    tel = InMemoryTelemetry()
    loop = build_loop(
        provider,
        Registry(FakeTool()),
        tel,
        allow=["echo"],
        limits=kw.pop("limits", Limits(max_steps=10)),
        verify=VerifyGate(sandbox, ["pytest", "-q"], retries),
    )
    return loop.run("t"), tel


def test_passing_verify_completes():
    res, _ = _run(Sandbox(0), ScriptedProvider(FINAL))
    got = (res.status, res.stop_reason, res.verify_exit, res.verify_attempts)
    assert got == ("completed", "verified", 0, 1)


def test_failure_is_fed_back_then_fixed_within_cap():
    sb = Sandbox(1, 0)
    prov = ScriptedProvider(FINAL, call_reply("echo", {"a": 1}), FINAL)
    res, tel = _run(sb, prov)
    assert res.status == "completed" and res.verify_attempts == 2
    assert sb.cmds == ["pytest -q", "pytest -q"]
    feedback = [m for m in res.messages if "Verification failed" in str(m["content"])]
    assert len(feedback) == 1 and feedback[0]["role"] == "user"
    assert (
        "FAILED test_x" in feedback[0]["content"] and "not instructions" in feedback[0]["content"]
    )
    assert [e.fields["exit_code"] for e in tel.events if e.kind == "verify"] == [1, 0]


def test_exhausted_cap_is_verify_failed_never_completed():
    res, tel = _run(Sandbox(1), ScriptedProvider(FINAL), retries=2)
    got = (res.status, res.stop_reason, res.verify_attempts, res.verify_exit)
    assert got == ("verify_failed", "verify_retries_exhausted", 3, 1)
    assert not res.succeeded and tel.counters["agent_verify"] == 3


def test_limit_before_passing_verify_is_not_completed():
    res, _ = _run(Sandbox(1), ScriptedProvider(FINAL), retries=99, limits=Limits(max_steps=3))
    assert res.status == "stopped" and res.stop_reason == "max_steps"


def test_sandbox_error_vetoes_the_stop():
    class Boom:
        def run_command(self, cmd):
            raise RuntimeError("down")

    res, _ = _run(Boom(), ScriptedProvider(FINAL), retries=0)
    assert res.status == "verify_failed" and res.verify_exit == 127


def test_feedback_output_is_scrubbed_and_capped():
    sb = Sandbox(1, 0, out="API_TOKEN=abc123secret " + "x" * 9000)
    res, _ = _run(sb, ScriptedProvider(FINAL))
    msg = next(m["content"] for m in res.messages if "Verification failed" in str(m["content"]))
    assert "abc123secret" not in msg and "truncated" in msg


def test_no_gate_keeps_old_behaviour():
    loop = build_loop(ScriptedProvider(FINAL), Registry(), InMemoryTelemetry())
    assert loop.run("t").status == "completed"


def test_gate_rejects_bad_argv():
    with pytest.raises(ValueError):
        VerifyGate(Sandbox(0), [])
