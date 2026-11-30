"""YoloPrompter and run_yolo: auto-approval through the real approval machinery, nothing more."""

import pytest
import structlog

from harness_core.kernel.approvals import (
    YoloPrompter,
)
from harness_core.kernel.approvals.prompt import build_prompt
from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.loop import run_yolo
from harness_core.kernel.tools import ShellTool

from ..hardline.helpers import Probe
from ..loop.helpers import FINAL, call_reply
from ..tools.helpers import RecordingSandbox
from .yolo_support import bypasses, rig, yolo

SECRET = "sk-abcdef123456"


@pytest.fixture(autouse=True)
def _no_ambient_yolo(monkeypatch):
    monkeypatch.delenv("HARNESS_YOLO", raising=False)


def test_dangerous_shell_call_is_gated_without_yolo_and_runs_with_it():
    sandbox = RecordingSandbox()
    replies = (call_reply("shell", {"argv": ["rm", "-rf", "./build"]}), FINAL)
    loop, ap, tel = rig(ShellTool(sandbox), *replies)
    assert loop.run("go").status == "awaiting_approval" and sandbox.cmds == []
    loop, ap, tel = rig(ShellTool(sandbox), *replies)
    res = yolo(loop, ap, tel)
    assert res.status == "completed" and sandbox.cmds == ["rm -rf ./build"]


def test_dangerous_sql_without_where_runs_under_yolo_only():
    tool = Probe("run_sql", "sql")
    replies = (call_reply("run_sql", {"sql": "DELETE FROM t"}), FINAL)
    loop, ap, tel = rig(tool, *replies)
    assert loop.run("go").status == "awaiting_approval" and tool.runs == []
    loop, ap, tel = rig(tool, *replies)
    assert yolo(loop, ap, tel).status == "completed" and len(tool.runs) == 1


def test_irreversible_tier_call_runs_under_yolo():
    tool = Probe("drop", risk=RiskTier.IRREVERSIBLE_WRITE)
    loop, ap, tel = rig(tool, call_reply("drop", {"t": "a"}), FINAL)
    res = yolo(loop, ap, tel)
    assert res.status == "completed" and len(tool.runs) == 1


@pytest.mark.parametrize(
    ("name", "args", "surface"),
    [
        ("shell", {"argv": ["rm", "-rf", "/"]}, "shell"),
        ("run_sql", {"sql": "DROP DATABASE x"}, "sql"),
        ("delete_database", {}, None),
    ],
)
def test_hardline_call_is_refused_under_yolo_and_never_requests_approval(name, args, surface):
    tool = Probe(name, surface)
    loop, ap, tel = rig(tool, call_reply(name, args), FINAL)
    res = yolo(loop, ap, tel)
    assert tool.runs == [] and res.status == "completed" and bypasses(tel) == []
    assert len([e for e in tel.events if e.kind == "hardline_denied"]) == 1


def test_each_auto_grant_logs_one_warning_and_one_event_without_arguments():
    tool = Probe("drop", risk=RiskTier.IRREVERSIBLE_WRITE)
    loop, ap, tel = rig(tool, call_reply("drop", {"api_key": SECRET}), FINAL)
    with structlog.testing.capture_logs() as logs:
        yolo(loop, ap, tel)
    (event,) = bypasses(tel)
    assert set(event.fields) == {"tool", "risk", "request_id"}
    assert event.fields["tool"] == "drop" and event.fields["risk"] == "irreversible_write"
    warnings = [e for e in logs if e["event"] == "yolo_bypass"]
    assert len(warnings) == 1 and warnings[0]["log_level"] == "warning"
    assert SECRET not in repr(logs) and SECRET not in repr(tel.events)


@pytest.mark.parametrize("value", ["true", "yes", "on", "0", "", " 1", "01", "TRUE"])
def test_only_the_exact_value_one_enables_the_prompter(monkeypatch, value):
    monkeypatch.setenv("HARNESS_YOLO", value)
    assert YoloPrompter().enabled is False


def test_exact_value_one_or_explicit_argument_enables_it(monkeypatch):
    assert YoloPrompter().enabled is False and YoloPrompter(True).enabled is True
    monkeypatch.setenv("HARNESS_YOLO", "1")
    assert YoloPrompter().enabled is True and YoloPrompter(False).enabled is False
    with pytest.raises(TypeError):
        YoloPrompter("yes")


def test_a_disabled_prompter_denies():
    assert YoloPrompter(False).ask(build_prompt("r1", "t", "read", {}), 1) == "deny"


def test_run_yolo_refuses_when_disabled_and_never_starts_the_run():
    tool = Probe("t")
    loop, ap, _ = rig(tool, call_reply("t", {}), FINAL)
    with pytest.raises(RuntimeError, match="HARNESS_YOLO"):
        run_yolo(loop, "go", ap)
    assert tool.runs == [] and loop._provider.calls == 0


def test_run_yolo_enabled_by_the_environment(monkeypatch):
    monkeypatch.setenv("HARNESS_YOLO", "1")
    tool = Probe("drop", risk=RiskTier.IRREVERSIBLE_WRITE)
    loop, ap, _ = rig(tool, call_reply("drop", {}), FINAL)
    assert run_yolo(loop, "go", ap).status == "completed" and len(tool.runs) == 1
