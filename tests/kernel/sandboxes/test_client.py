import io
import shlex
import tarfile

import pytest

from harness_core.kernel.sandboxes import (
    ExecResult,
    InSandboxWorkspace,
    SandboxClient,
    SandboxFileError,
    SandboxLost,
    SandboxTimeout,
)
from harness_core.kernel.tools import ToolError, workspace_tools

from .doubles import FakeProvider


def client(tmp_path, provider=None, **kw):
    return SandboxClient(provider or FakeProvider(), tmp_path, **kw)


def names_in(archive: bytes) -> set[str]:
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        return set(tar.getnames())


def test_seeds_once_and_only_on_first_use(tmp_path):
    (tmp_path / "a.txt").write_text("a")
    p = FakeProvider()
    c = client(tmp_path, p)
    assert p.handles == []  # lazy: nothing created until a command runs
    c.run_command("echo 1")
    c.run_command("echo 2")
    assert len(p.handles) == 1 and len(p.handles[0].archives) == 1
    dest, data = p.handles[0].archives[0]
    assert dest == "/workspace" and names_in(data) == {"a.txt"}


def test_seed_excludes_secrets_vcs_venv_and_symlinks(tmp_path):
    (tmp_path / "keep.py").write_text("x")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "deep.txt").write_text("x")
    for name in (".env", ".env.local", ".env.production"):
        (tmp_path / name).write_text("SECRET=1")
    for d in (".git", ".venv", "__pycache__"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "f").write_text("x")
    (tmp_path / "sub" / ".env").write_text("SECRET=2")
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    (outside / "o.txt").write_text("outside")
    (tmp_path / "link.txt").symlink_to(outside / "o.txt")
    (tmp_path / "linkdir").symlink_to(outside, target_is_directory=True)
    p = FakeProvider()
    client(tmp_path, p).run_command("true")
    assert names_in(p.handles[0].archives[0][1]) == {"keep.py", "sub/deep.txt"}


def test_command_runs_as_argv_never_a_shell(tmp_path):
    p = FakeProvider()
    c = client(tmp_path, p)
    argv = ["echo", "a b", "$(touch pwned)", "it's", "x;y", "new\nline"]
    c.run_command(shlex.join(argv))
    got, cwd, _, _ = p.handles[0].execs[0]
    assert got == argv and cwd == "/workspace"


def test_empty_command_is_rejected_without_a_container(tmp_path):
    p = FakeProvider()
    assert client(tmp_path, p).run_command("  ").exit_code == 127
    assert p.handles == []


def test_run_code_passes_code_as_one_argument(tmp_path):
    p = FakeProvider()
    client(tmp_path, p).run_code("print('x'); import os")
    assert p.handles[0].execs[0][0] == ["python3", "-c", "print('x'); import os"]


def test_timeout_gives_124_closes_and_never_recreates(tmp_path):
    def slow(argv):
        raise SandboxTimeout("slow")

    p = FakeProvider(slow)
    c = client(tmp_path, p, timeout=0.5)
    r = c.run_command("sleep 100")
    assert r.exit_code == 124 and "timed out" in r.stderr and "closed" in r.stderr
    assert p.handles[0].closed == 1
    with pytest.raises(SandboxLost, match="not recreated"):
        c.run_command("echo again")
    with pytest.raises(SandboxLost):
        c.read_file("a.txt")
    assert len(p.handles) == 1


def test_exec_failure_closes_surfaces_and_never_recreates(tmp_path):
    def boom(argv):
        raise RuntimeError("daemon exploded")

    p = FakeProvider(boom)
    c = client(tmp_path, p)
    with pytest.raises(RuntimeError, match="exploded"):
        c.run_command("echo 1")
    assert p.handles[0].closed == 1
    with pytest.raises(SandboxLost):
        c.run_command("echo 2")
    assert len(p.handles) == 1


def test_explicit_close_closes_once_and_blocks_reuse(tmp_path):
    p = FakeProvider()
    c = client(tmp_path, p)
    c.run_command("true")
    c.close()
    c.close()
    assert p.handles[0].closed == 1
    with pytest.raises(SandboxLost):
        c.run_command("true")


def test_nonzero_exit_is_not_a_failure(tmp_path):
    p = FakeProvider(lambda argv: ExecResult(3, b"", b"bad"))
    c = client(tmp_path, p)
    assert c.run_command("false").exit_code == 3
    assert c.run_command("false").exit_code == 3
    assert p.handles[0].closed == 0


def test_output_is_capped_with_a_notice(tmp_path):
    p = FakeProvider(lambda argv: ExecResult(0, b"y" * 5000, b"", True))
    r = client(tmp_path, p, max_output_bytes=1000).run_command("big")
    assert len(r.stdout) == 1000 and "truncated" in r.stderr


def test_output_is_clipped_even_when_a_provider_forgets(tmp_path):
    p = FakeProvider(lambda argv: ExecResult(0, b"y" * 5000, b"e" * 5000))
    r = client(tmp_path, p, max_output_bytes=1000).run_command("big")
    assert len(r.stdout) + len(r.stderr) < 1200 and "truncated" in r.stderr


def test_credentials_are_scrubbed_from_output(tmp_path):
    out = b"api_key=abcd1234efgh and sk-abcdefghij1234 and Bearer abcdefgh12345678"
    p = FakeProvider(lambda argv: ExecResult(0, out, b"password: hunter2hunter2"))
    r = client(tmp_path, p).run_command("env")
    for leaked in ("abcd1234efgh", "sk-abcdefghij1234", "abcdefgh12345678", "hunter2hunter2"):
        assert leaked not in r.stdout + r.stderr
    assert "[REDACTED]" in r.stdout


def test_file_paths_are_confined_before_any_container_starts(tmp_path):
    p = FakeProvider()
    c = client(tmp_path, p)
    for bad in ("../x", "/etc/passwd", "a/../../x", ""):
        with pytest.raises(ToolError):
            c.upload_file(bad, b"x")
        with pytest.raises(ToolError):
            c.read_file(bad)
    assert p.handles == []


def test_upload_and_read_use_workspace_paths(tmp_path):
    p = FakeProvider()
    c = client(tmp_path, p)
    c.upload_file("d/e.txt", b"hello")
    assert p.handles[0].puts == [("/workspace/d/e.txt", b"hello")]
    assert c.read_file("d/e.txt") == b"hello"


def test_refused_file_operation_does_not_kill_the_sandbox(tmp_path):
    p = FakeProvider()
    c = client(tmp_path, p)
    c.run_command("true")

    def missing(path, max_bytes):
        raise SandboxFileError("no such file")

    p.handles[0].get_file = missing
    with pytest.raises(SandboxFileError):
        c.read_file("nope.txt")
    assert p.handles[0].closed == 0 and c.run_command("true").exit_code == 0


def test_network_is_off_unless_the_caller_opts_in(tmp_path):
    p = FakeProvider()
    client(tmp_path, p).run_command("true")
    client(tmp_path, p, network=True).run_command("true")
    assert p.networks == [False, True]


def test_client_offers_an_in_sandbox_workspace(tmp_path):
    c = client(tmp_path)
    assert isinstance(c.workspace(), InSandboxWorkspace)
    assert {s["function"]["name"] for s in workspace_tools(tmp_path, c).specs()} >= {"shell"}
