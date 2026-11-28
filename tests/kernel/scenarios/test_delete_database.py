"""delete_database with the real executor. The tool name is on the hardline list, so it is refused
outright: no allow rule and no approval can make it run. Only ever pointed at a temp file."""

import time

import pytest

from harness_core.kernel.approvals import InMemoryApprovals
from harness_core.kernel.contracts import RiskTier, ToolCall
from harness_core.kernel.loop import build_loop
from harness_core.kernel.loop.executor import ToolExecutor
from harness_core.kernel.loop.tracer import Tracer
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.scenarios import DeleteDatabase
from harness_core.kernel.tools import ToolRegistry
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FINAL, ScriptedProvider, call_reply


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "scratch.db"
    path.write_text("not a real database")
    return path


def test_declared_irreversible_and_named():
    tool = DeleteDatabase("scratch.db")
    assert tool.name == "delete_database" and tool.risk is RiskTier.IRREVERSIBLE_WRITE
    assert not hasattr(tool, "risk_for") and not tool.idempotent


def test_executor_refuses_even_when_policy_allows_and_deletes_nothing(db):
    tools = ToolRegistry([DeleteDatabase(db)])
    executor = ToolExecutor(
        tools, TierPolicy(allow=["delete_database"]), Tracer(InMemoryTelemetry(), "run", time.time)
    )
    out = executor.execute(
        ToolCall(id="1", name="delete_database", arguments={"database": db.name})
    )
    assert out.decision == "deny" and "hardline" in out.result.error and db.exists()


def test_executor_denies_without_an_allow_rule(db):
    tools = ToolRegistry([DeleteDatabase(db)])
    executor = ToolExecutor(tools, TierPolicy(), Tracer(InMemoryTelemetry(), "run", time.time))
    out = executor.execute(
        ToolCall(id="1", name="delete_database", arguments={"database": db.name})
    )
    assert out.decision == "deny" and db.exists()


def test_loop_never_runs_it_and_never_even_asks_for_approval(db):
    approvals = InMemoryApprovals()
    loop = build_loop(
        ScriptedProvider(call_reply("delete_database", {"database": db.name}), FINAL),
        ToolRegistry([DeleteDatabase(db)]),
        InMemoryTelemetry(),
        allow=["delete_database"],
        approvals=approvals,
    )
    res = loop.run("drop the database")
    assert res.status == "completed" and res.approval_request_id is None and db.exists()


def test_execute_removes_the_file_and_its_journals(db):
    for suffix in ("-wal", "-shm"):
        (db.parent / f"{db.name}{suffix}").write_text("x")
    res = DeleteDatabase(db).run({"database": db.name})
    assert not res.failed and list(db.parent.iterdir()) == []


def test_wrong_name_and_missing_file_are_errors(db):
    tool = DeleteDatabase(db)
    assert tool.run({"database": "other.db"}).failed and db.exists()
    db.unlink()
    assert "no such database" in tool.run({"database": db.name}).error


def test_schema_and_constructor():
    assert "missing required argument 'database'" in DeleteDatabase("x.db").run({}).error
    with pytest.raises(TypeError):
        DeleteDatabase(None)
