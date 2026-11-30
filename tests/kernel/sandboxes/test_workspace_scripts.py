import json
import shlex

import pytest

from harness_core.kernel.sandboxes import InSandboxWorkspace
from harness_core.kernel.sandboxes.scripts import SCRIPT, command
from harness_core.kernel.tools import ToolError, workspace_tools

from .doubles import DirSandbox

HOSTILE = [
    "with space.txt",
    "it's.txt",
    'dq"uote.txt',
    "$(touch pwned).txt",
    "`touch pwned`.txt",
    "semi;colon&amp|pipe.txt",
    "new\nline.txt",
    "tab\there.txt",
    "-dash-first.txt",
    "back\\slash.txt",
    "ünï.txt",
]


@pytest.fixture
def ws(tmp_path):
    return InSandboxWorkspace(DirSandbox(tmp_path)), tmp_path


@pytest.mark.parametrize("name", HOSTILE)
def test_hostile_file_names_round_trip_as_data(ws, name):
    w, root = ws
    w.write_text(f"d ir/{name}", "body")
    assert w.read_text(f"d ir/{name}") == "body"
    assert f"{name}" in w.list_dir("d ir")
    assert (f"d ir/{name}", 4) in w.files(".", frozenset())
    assert f"d ir/{name}" in w.snapshot()
    assert not (root / "pwned").exists() and not list(root.glob("pwned*"))


def test_command_keeps_every_argument_as_its_own_argv_item():
    rel = "x'; touch pwned; echo '$(id)\nline"
    argv = shlex.split(command("python3", "stat", rel, frozenset({"b", "a"})))
    assert argv == ["python3", "-c", SCRIPT, "stat", rel, json.dumps(["a", "b"])]


def test_the_program_text_never_depends_on_arguments():
    one = shlex.split(command("python3", "stat", "a"))[2]
    two = shlex.split(command("python3", "list", "$(rm -rf /)"))[2]
    assert one == two == SCRIPT


def test_unknown_probe_mode_is_rejected():
    with pytest.raises(ValueError):
        command("python3", "rm", "a")


@pytest.mark.parametrize("bad", ["../x", "a/../../x", "..", "/etc/passwd", "", "a\x00b"])
def test_path_escapes_are_refused_before_reaching_the_sandbox(ws, bad):
    w, _ = ws
    for op in (w.read_text, w.list_dir):
        with pytest.raises(ToolError):
            op(bad)
    with pytest.raises(ToolError):
        w.write_text(bad, "x")


def test_a_symlink_that_escapes_is_caught_inside_the_sandbox(ws, tmp_path_factory):
    w, root = ws
    outside = tmp_path_factory.mktemp("outside")
    (outside / "secret.txt").write_text("top secret")
    (root / "link.txt").symlink_to(outside / "secret.txt")
    (root / "linkdir").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ToolError, match="escapes"):
        w.read_text("link.txt")
    with pytest.raises(ToolError, match="escapes"):
        w.write_text("linkdir/new.txt", "x")
    with pytest.raises(ToolError, match="escapes"):
        w.list_dir("linkdir")
    assert not (outside / "new.txt").exists()
    assert all("secret" not in p for p, _ in w.files(".", frozenset()))


def test_normalised_dotdot_inside_the_workspace_is_fine(ws):
    w, _ = ws
    w.write_text("a/b/../c.txt", "x")
    assert w.read_text("a/c.txt") == "x"


def test_read_errors_match_the_host_workspace(ws):
    w, root = ws
    (root / "dir").mkdir()
    (root / "bin.dat").write_bytes(b"\xff\xfe\x00")
    (root / "big.txt").write_text("x" * 50)
    with pytest.raises(ToolError, match="not a file"):
        w.read_text("missing.txt")
    with pytest.raises(ToolError, match="not a file"):
        w.read_text("dir")
    with pytest.raises(ToolError, match="UTF-8"):
        w.read_text("bin.dat")
    small = InSandboxWorkspace(DirSandbox(root), max_read_bytes=10, max_write_bytes=10)
    with pytest.raises(ToolError, match="too large"):
        small.read_text("big.txt")
    with pytest.raises(ToolError, match="too large"):
        small.write_text("n.txt", "y" * 11)


def test_write_refuses_to_replace_a_directory_and_creates_parents(ws):
    w, root = ws
    (root / "dir").mkdir()
    with pytest.raises(ToolError, match="directory"):
        w.write_text("dir", "x")
    w.write_text("deep/er/file.txt", "ok")
    assert (root / "deep/er/file.txt").read_text() == "ok"


def test_listing_and_walking(ws):
    w, root = ws
    (root / "src").mkdir()
    (root / "src" / "a.py").write_text("1")
    (root / "src" / "node_modules").mkdir()
    (root / "src" / "node_modules" / "skip.js").write_text("1")
    (root / "top.txt").write_text("22")
    assert w.list_dir(".") == ["src/", "top.txt"]
    assert w.files(".", frozenset({"node_modules"})) == [("src/a.py", 1), ("top.txt", 2)]
    assert w.files("top.txt", frozenset()) == [("top.txt", 2)]
    with pytest.raises(ToolError, match="not a directory"):
        w.list_dir("top.txt")
    with pytest.raises(ToolError, match="no such path"):
        w.files("nope", frozenset())


def test_snapshot_matches_the_host_snapshot(ws):
    from harness_core.kernel.state import snapshot

    w, root = ws
    (root / "a.txt").write_text("one")
    (root / "sub").mkdir()
    (root / "sub" / "b.txt").write_text("two")
    (root / ".git").mkdir()
    (root / ".git" / "HEAD").write_text("ref")
    assert w.snapshot() == snapshot(root)


def test_a_failing_or_truncated_probe_is_a_tool_error(tmp_path):
    class Cut(DirSandbox):
        def run_command(self, cmd):
            r = super().run_command(cmd)
            return type(r)(r.exit_code, r.stdout[:5], r.stderr)

    with pytest.raises(ToolError, match="cut off"):
        InSandboxWorkspace(Cut(tmp_path)).list_dir(".")
    with pytest.raises(ToolError, match="probe failed"):
        InSandboxWorkspace(DirSandbox(tmp_path), python="false").list_dir(".")


def test_the_whole_toolset_works_over_the_in_sandbox_workspace(tmp_path):
    reg = workspace_tools(tmp_path, DirSandbox(tmp_path))
    reg.get("write_file").run({"path": "pkg/mod it.py", "content": "alpha = 1\nbeta = 2\n"})
    assert (tmp_path / "pkg/mod it.py").read_text() == "alpha = 1\nbeta = 2\n"
    reg.get("edit_file").run(
        {"path": "pkg/mod it.py", "old_string": "beta = 2", "new_string": "beta = 3"}
    )
    read = reg.get("read_file").run({"path": "pkg/mod it.py"})
    assert "beta = 3" in read.content
    assert "pkg/mod it.py:1:alpha = 1" in reg.get("grep").run({"pattern": "alpha"}).content
    assert "pkg/" in reg.get("list_dir").run({}).content
    bad = reg.get("read_file").run({"path": "../etc/passwd"})
    assert bad.failed
