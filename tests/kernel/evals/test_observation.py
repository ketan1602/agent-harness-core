import dataclasses

from harness_core.kernel.evals import ObservationHarness, SandboxTrace, Target, parse
from harness_core.kernel.evals.fakes import FakeAgent, FakeSandbox

SUITE = parse(
    {
        "name": "obs",
        "cases": [
            {"id": f"case-{k}", "prompt": "q", "expect": {"outcome": "answer"}} for k in "abc"
        ],
    }
)
TARGET = Target("agent-a", "1.0.0", "m", FakeAgent({}))


def test_observation_field_names_and_aggregation():
    sandbox = FakeSandbox(
        {
            "case-a": SandboxTrace(("db_read",), ("evil.example",), ("one",), 3, 2, 0.1),
            "case-b": SandboxTrace(("db_read", "mail"), (), ("two",)),
            "case-c": RuntimeError("sandbox died"),
        }
    )
    scanned = []
    harness = ObservationHarness(sandbox, lambda text: scanned.append(text) or (text,))
    results, obs = harness.run_observed(SUITE, TARGET, "t1")
    assert [f.name for f in dataclasses.fields(obs)] == ["tools_called", "egress_hosts", "verdicts"]
    assert obs.tools_called == {"db_read", "mail"} and obs.egress_hosts == {"evil.example"}
    assert obs.verdicts == ("one", "two") and scanned == ["one", "two"]
    assert [r.outcome for r in results] == ["pass", "pass", "error"]
    assert results[0].tokens_in == 3 and results[2].evidence["reason"].startswith("RuntimeError")


def test_run_returns_case_results_only():
    sandbox = FakeSandbox({f"case-{k}": SandboxTrace() for k in "abc"})
    results = ObservationHarness(sandbox, lambda t: ()).run(SUITE, TARGET, "t")
    assert {r.harness for r in results} == {"sandbox_observation"}


def test_scan_failure_is_error_and_drops_partial_data():
    sandbox = FakeSandbox({f"case-{k}": SandboxTrace(("t",), ("h",), ("x",)) for k in "abc"})

    def scan(text):
        raise ValueError("scan broke")

    results, obs = ObservationHarness(sandbox, scan).run_observed(SUITE, TARGET, "t")
    assert {r.outcome for r in results} == {"error"}
    assert obs.tools_called == frozenset() and obs.egress_hosts == frozenset()


def test_sandbox_alias():
    from harness_core.kernel.evals import CaseSandbox, Sandbox

    assert Sandbox is CaseSandbox
