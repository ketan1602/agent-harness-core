"""RunPayloads implementations, and the package boundary (neither engine nor kernel imports it)."""

import subprocess
import sys
from pathlib import Path

import pytest

import harness_core
from harness_core.bridge import Capabilities, DirectoryPayloads, InMemoryPayloads
from harness_core.engine.testkit import FakeClock, InMemoryStore
from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.loop import AllowRulesPolicy

from .support import FINAL, ByStepProvider, CountingTool, Tools, make_env, reply


def test_directory_payloads_carry_a_run_across_a_restart_through_an_approval(tmp_path):
    tool = CountingTool("pay", RiskTier.IRREVERSIBLE_WRITE, idempotent=False)
    policy = AllowRulesPolicy(ask=["pay"])

    def factory(run_id):
        return Capabilities(
            ByStepProvider(reply("pay", {"invoice": 4711}), FINAL), Tools(tool), policy
        )

    first = make_env(
        InMemoryStore(),
        FakeClock(),
        None,
        Tools(tool),
        policy,
        60,
        DirectoryPayloads(tmp_path, factory),
    )
    run = first.start(task="pay invoice 4711")
    assert (tmp_path / "tasks" / f"{run.run_id}.json").is_file()
    assert first.worker().run_once() == "lease_lost" and tool.runs == 0
    # a new process: same engine store, same directory, fresh payloads and activity
    second = make_env(
        first.store,
        first.clock,
        None,
        Tools(tool),
        policy,
        60,
        DirectoryPayloads(tmp_path, factory),
    )
    first.decide(run.run_id, "approved")
    assert first.run(run.run_id).state == "queued"
    assert second.worker("w2").run_once() == "succeeded" and tool.runs == 1
    assert (tmp_path / "checkpoints" / run.run_id / "approvals").is_dir()


def test_a_missing_task_is_a_loud_lookup_error(tmp_path):
    payloads = InMemoryPayloads(lambda run_id: None)
    with pytest.raises(LookupError, match="no task stored"):
        payloads.task("run-x")
    with pytest.raises(LookupError, match="no task stored"):
        DirectoryPayloads(tmp_path, lambda run_id: None).task("run-x")


def test_directory_payloads_refuse_a_run_id_that_escapes_the_root(tmp_path):
    with pytest.raises(ValueError, match="invalid store key"):
        DirectoryPayloads(tmp_path, lambda run_id: None).put_task("../evil", "x")


def test_task_round_trip(tmp_path):
    payloads = DirectoryPayloads(tmp_path, lambda run_id: None)
    payloads.put_task("run-1", "multi\nline task")
    assert payloads.task("run-1") == "multi\nline task"


def test_neither_engine_nor_kernel_imports_the_bridge():
    root = Path(harness_core.__file__).parent
    offenders = [
        str(p)
        for pkg in ("engine", "kernel")
        for p in (root / pkg).rglob("*.py")
        if "harness_core.bridge" in p.read_text()
    ]
    assert offenders == []
    code = (
        "import sys, harness_core.engine, harness_core.kernel.loop;"
        "sys.exit(1 if any(m.startswith('harness_core.bridge') for m in sys.modules) else 0)"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], check=False, capture_output=True, timeout=60
    )
    assert done.returncode == 0, done.stderr
