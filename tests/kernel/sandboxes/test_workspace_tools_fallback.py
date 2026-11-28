import pytest

from harness_core.kernel.sandboxes import InSandboxWorkspace
from harness_core.kernel.tools import UnsafeLocalSandbox, workspace_tools
from harness_core.kernel.tools.workspace_tools import _workspace_of
from tests.kernel.tools.helpers import RecordingSandbox

from .doubles import DirSandbox


def test_a_sandbox_with_its_own_workspace_is_used_as_before(tmp_path):
    sb = UnsafeLocalSandbox(tmp_path)
    assert _workspace_of(sb) is sb.workspace()


def test_a_protocol_only_sandbox_gets_the_in_sandbox_workspace(tmp_path):
    ws = _workspace_of(DirSandbox(tmp_path))
    assert isinstance(ws, InSandboxWorkspace)
    names = {s["function"]["name"] for s in workspace_tools(tmp_path, DirSandbox(tmp_path)).specs()}
    assert names == {"read_file", "list_dir", "grep", "write_file", "edit_file", "shell"}


def test_a_sandbox_that_cannot_back_a_workspace_still_fails_loudly(tmp_path):
    with pytest.raises(TypeError, match="workspace"):
        workspace_tools(tmp_path, RecordingSandbox())


def test_the_shell_tool_and_file_tools_share_the_same_files(tmp_path):
    reg = workspace_tools(tmp_path, DirSandbox(tmp_path))
    reg.get("write_file").run({"path": "n.txt", "content": "from-tool"})
    out = reg.get("shell").run({"argv": ["cat", "n.txt"]}).content
    assert "from-tool" in out
    reg.get("shell").run({"argv": ["cp", "n.txt", "m.txt"]})
    assert reg.get("read_file").run({"path": "m.txt"}).content == "from-tool"
