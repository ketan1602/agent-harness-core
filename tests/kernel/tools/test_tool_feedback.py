"""Tool feedback the model can act on: list_dir accepts an empty path as the root, and a shell denial names what is allowed."""

from harness_core.kernel.profiles import coding_loop
from harness_core.kernel.tools import ListDir, ShellTool, UnsafeLocalSandbox, Workspace
from harness_core.kernel.trace import InMemoryTelemetry
from tests.kernel.loop.helpers import FINAL, call_reply
from tests.kernel.tools.helpers import RecordingSandbox


def test_list_dir_treats_empty_or_missing_path_as_the_root(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    tool = ListDir(Workspace(tmp_path))
    assert (
        tool.run({"path": ""}).content
        == tool.run({}).content
        == tool.run({"path": "."}).content
        == "a.txt"
    )
    assert "'.'" in tool.description


def test_shell_names_what_is_allowed_only_when_told():
    plain = ShellTool(RecordingSandbox())
    assert plain.deny_hint == "" and "Allowed here" not in plain.description
    hinted = ShellTool(RecordingSandbox(), allowed=(("python", "-m", "pytest"), ("git", "status")))
    assert "python -m pytest; git status" in hinted.description
    assert hinted.deny_hint == " Allowed shell commands: python -m pytest; git status."


def test_coding_loop_denial_tells_the_model_the_allowed_commands(tmp_path):
    seen = []

    class Recorder:
        def __init__(self):
            self.replies = [call_reply("shell", {"argv": ["bash", "-lc", "pytest -q"]}), FINAL]

        def complete(self, messages, tools):
            seen.append([dict(m) for m in messages])
            return self.replies[len(seen) - 1]

    coding_loop(
        Recorder(), tmp_path, UnsafeLocalSandbox(tmp_path), InMemoryTelemetry(), ["true"]
    ).run("t")
    tool_msg = next(m for m in seen[1] if m["role"] == "tool")
    assert "denied by policy" in tool_msg["content"] and "python -m pytest" in tool_msg["content"]
