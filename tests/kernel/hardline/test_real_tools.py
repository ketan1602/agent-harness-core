"""The real ShellTool and executor edge cases around the hardline check."""

from harness_core.kernel.loop import Limits, build_loop
from harness_core.kernel.loop.executor import ToolExecutor
from harness_core.kernel.loop.tracer import Tracer
from harness_core.kernel.tools import ShellTool
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FINAL, ScriptedProvider, call_reply
from ..tools.helpers import RecordingSandbox
from .helpers import AllowAll, Probe, Registry, named, shell, sql


def loop_for(tool, *, allow, replies):
    provider = ScriptedProvider(*replies)
    tel = InMemoryTelemetry()
    return build_loop(provider, Registry(tool), tel, allow=allow, limits=Limits(max_steps=6)), tel


def one_call(name, args):
    return [call_reply(name, args), FINAL]


def test_real_shell_tool_never_reaches_the_sandbox():
    sandbox = RecordingSandbox()
    loop, _ = loop_for(
        ShellTool(sandbox), allow=["shell"], replies=one_call("shell", {"argv": ["rm", "-rf", "/"]})
    )
    loop.run("task")
    assert sandbox.cmds == []


def test_real_shell_tool_still_runs_a_safe_command():
    sandbox = RecordingSandbox()
    loop, _ = loop_for(
        ShellTool(sandbox), allow=["shell"], replies=one_call("shell", {"argv": ["ls", "-la"]})
    )
    assert loop.run("task").succeeded and sandbox.cmds == ["ls -la"]


def test_unregistered_hardline_tool_name_is_denied_not_unknown():
    execu = ToolExecutor(Registry(), AllowAll(), Tracer(InMemoryTelemetry(), "r", float))
    out = execu.execute(named("delete_database"), approved=True)
    assert out.result.error == "denied: hardline tool.delete_database"


def test_safe_calls_are_unaffected():
    tool = Probe("shell", "shell")
    execu = ToolExecutor(Registry(tool), AllowAll(), Tracer(InMemoryTelemetry(), "r", float))
    assert execu.execute(shell("ls")).decision == "allow" and len(tool.runs) == 1
    sql_tool = Probe("run_sql", "sql")
    execu = ToolExecutor(Registry(sql_tool), AllowAll(), Tracer(InMemoryTelemetry(), "r", float))
    assert execu.execute(sql("SELECT 1")).decision == "allow" and len(sql_tool.runs) == 1
