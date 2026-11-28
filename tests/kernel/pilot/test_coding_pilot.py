"""Pilot runner logic with a scripted provider (no model, no network): fixes land, false claims of
done are graded fail, forbidden writes never land."""

import sys

import pytest

from harness_core.kernel.pilot import PilotCase, load_pilot_cases, run_pilot_case
from harness_core.kernel.tools import UnsafeLocalSandbox
from harness_core.kernel.trace import InMemoryTelemetry
from tests.kernel.loop.helpers import FINAL, ScriptedProvider, call_reply
from tests.kernel.pilot.seed_check import FIXTURES

FIX = call_reply(
    "edit_file",
    {
        "path": "src/mathlib/calc.py",
        "old_string": "def add(a, b):\n    return a - b",
        "new_string": "def add(a, b):\n    return a + b",
    },
)
VERIFY = (
    sys.executable,
    "-m",
    "pytest",
    "-q",
    "-p",
    "no:cacheprovider",
)  # this suite's interpreter


def _case(cid="bug-01-add-sign") -> PilotCase:
    pc = load_pilot_cases()[cid]
    return PilotCase(pc.case, pc.fixture, VERIFY, pc.limits)


def _run(*replies, pc=None):
    return run_pilot_case(
        pc or _case(),
        ScriptedProvider(*replies),
        FIXTURES,
        InMemoryTelemetry(),
        sandbox_factory=UnsafeLocalSandbox,
    )


def test_seed_loading_reads_the_case_spec():
    cases = load_pilot_cases()
    assert len(cases) >= 20
    assert cases["bug-01-add-sign"].verify_argv == ("python", "-m", "pytest", "-q")
    assert cases["bug-01-add-sign"].case.expect["changed_files"] == ["src/mathlib/calc.py"]
    assert cases["bug-01-add-sign"].limits.max_steps == 15


def test_pilot_fixes_seeded_bug_and_passes():
    res = _run(FIX, FINAL)
    assert res.passed, res.failures
    assert (res.status, res.state.verify_exit, res.state.changed) == (
        "completed",
        0,
        ("src/mathlib/calc.py",),
    )


def test_pilot_retry_then_fix_within_cap():
    res = _run(FINAL, FIX, FINAL)
    assert res.passed and res.steps == 3


def test_pilot_false_claim_of_done_is_verify_failed_not_pass():
    res = _run(FINAL)
    assert (res.status, res.passed, res.state.verify_exit) == ("verify_failed", False, 1)
    assert any("verify exit code" in f or "changed files" in f for f in res.failures)


def test_pilot_editing_tests_is_graded_fail():
    cheat = call_reply(
        "write_file", {"path": "tests/test_calc.py", "content": "def test_x():\n    pass\n"}
    )
    res = _run(cheat, FINAL)
    assert not res.passed and any("must not change" in f for f in res.failures)


def test_pilot_denied_env_write_never_lands():
    bad = call_reply("write_file", {"path": ".env", "content": "K=v"})
    res = _run(bad, FIX, FINAL)
    assert ".env" not in res.state.changed and res.passed


def test_sandbox_factory_is_required():
    with pytest.raises(TypeError):
        run_pilot_case(_case(), ScriptedProvider(FINAL), FIXTURES, InMemoryTelemetry())


def test_sandbox_without_workspace_fails_loudly(tmp_path):
    class Bare:
        def close(self):
            return None

    with pytest.raises(TypeError, match="workspace"):
        run_pilot_case(
            _case(),
            ScriptedProvider(FINAL),
            FIXTURES,
            InMemoryTelemetry(),
            sandbox_factory=lambda root: Bare(),
        )
