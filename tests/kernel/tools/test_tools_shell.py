import shlex
import sys

import pytest

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.tools import (
    ShellTool,
    UnsafeLocalSandbox,
    classify_argv,
    scrub_env,
    scrub_text,
    workspace_tools,
)
from tests.kernel.tools.helpers import RecordingSandbox


def test_argv_is_quoted_never_a_shell_string():
    sb = RecordingSandbox()
    ShellTool(sb).run({"argv": ["echo", "a; rm -rf /", "$(id)"]})
    assert shlex.split(sb.cmds[0]) == ["echo", "a; rm -rf /", "$(id)"]


def test_string_or_empty_argv_rejected():
    sb = RecordingSandbox()
    for bad in ("ls -la", [], [1]):
        assert ShellTool(sb).run({"argv": bad}).failed
    assert sb.cmds == []


def test_local_sandbox_runs_without_shell_in_workspace(tmp_path):
    sb = UnsafeLocalSandbox(tmp_path)
    r = ShellTool(sb).run({"argv": [sys.executable, "-c", "import os;print(os.getcwd())"]})
    assert str(tmp_path.resolve()) in r.content and "exit_code: 0" in r.content
    assert "$HOME" in ShellTool(sb).run({"argv": ["echo", "$HOME"]}).content  # no expansion


def test_timeout(tmp_path):
    sb = UnsafeLocalSandbox(tmp_path, timeout=0.5)
    r = ShellTool(sb).run({"argv": [sys.executable, "-c", "import time;time.sleep(5)"]})
    assert "exit_code: 124" in r.content and "timed out" in r.content


def test_missing_program_is_reported(tmp_path):
    r = ShellTool(UnsafeLocalSandbox(tmp_path)).run({"argv": ["definitely-not-a-program"]})
    assert "exit_code: 127" in r.content


def test_env_is_scrubbed(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_API_TOKEN", "sk-SECRET123456")
    assert "MY_API_TOKEN" not in scrub_env({"MY_API_TOKEN": "x", "PATH": "/bin"})
    code = "import os;print(os.environ.get('MY_API_TOKEN'))"
    r = ShellTool(UnsafeLocalSandbox(tmp_path)).run({"argv": [sys.executable, "-c", code]})
    assert "None" in r.content


def test_output_secrets_redacted_and_capped():
    stdout = "token=sk-SECRET123456 and Bearer abcdefgh12345 " + "x" * 100
    r = ShellTool(RecordingSandbox(stdout), max_output=60).run({"argv": ["env"]})
    assert "sk-SECRET" not in r.content and "abcdefgh12345" not in r.content
    assert "[truncated" in r.content
    assert "sk-SECRET" not in scrub_text("key sk-SECRET123456")
    assert scrub_text("plain text") == "plain text"


def test_risk_classification():
    R = RiskTier
    cases = {
        ("ls",): R.READ,
        ("git", "status"): R.READ,
        ("python", "-m", "pytest"): R.REVERSIBLE_WRITE,
        ("git", "commit", "-m", "x"): R.REVERSIBLE_WRITE,
        ("rm", "-rf", "x"): R.IRREVERSIBLE_WRITE,
        ("/bin/rm", "a"): R.IRREVERSIBLE_WRITE,
        ("git", "push", "--force"): R.IRREVERSIBLE_WRITE,
        ("git", "-C", ".", "reset", "--hard"): R.IRREVERSIBLE_WRITE,
        ("curl", "http://x"): R.IRREVERSIBLE_WRITE,
        ("bash", "-c", "ls"): R.IRREVERSIBLE_WRITE,
        ("find", ".", "-delete"): R.IRREVERSIBLE_WRITE,
        ("find", ".", "-name", "x"): R.READ,
        (): R.IRREVERSIBLE_WRITE,
    }
    for argv, tier in cases.items():
        assert classify_argv(list(argv)) is tier, argv


def test_risk_for_hands_the_per_call_tier_and_fails_closed_on_bad_argv():
    tool = ShellTool(RecordingSandbox())
    assert tool.risk_for({"argv": ["ls"]}) is RiskTier.READ
    assert tool.risk_for({"argv": ["rm", "-rf", "tests"]}) is RiskTier.IRREVERSIBLE_WRITE
    for bad in ({}, {"argv": "ls"}, {"argv": [1]}):
        assert tool.risk_for(bad) is RiskTier.IRREVERSIBLE_WRITE


class AskOnIrreversible:
    """Stand-in for a tier-driven policy: the per-call tier decides, the tool never runs unasked."""

    def decide(self, call, risk):
        return "ask" if risk is RiskTier.IRREVERSIBLE_WRITE else "allow"


def test_destructive_shell_call_is_gated_by_its_tier():
    sb = RecordingSandbox()
    tool, policy = ShellTool(sb), AskOnIrreversible()
    assert policy.decide(None, tool.risk_for({"argv": ["rm", "-rf", "tests"]})) == "ask"
    assert policy.decide(None, tool.risk_for({"argv": ["pytest"]})) == "allow"
    assert sb.cmds == []


def test_output_overflow_kills_and_bounds_memory(tmp_path):
    code = "import sys\nwhile True: sys.stdout.write('x'*65536); sys.stdout.flush()"
    sb = UnsafeLocalSandbox(tmp_path, timeout=20, max_output_bytes=100_000)
    r = sb.run_command(shlex.join([sys.executable, "-c", code]))
    assert r.exit_code == 137 and len(r.stdout) <= 100_000 and "output exceeded" in r.stderr


def test_output_under_cap_unchanged_and_stderr_captured(tmp_path):
    code = "import sys;print('out');print('err',file=sys.stderr);sys.exit(3)"
    sb = UnsafeLocalSandbox(tmp_path, max_output_bytes=1000)
    r = sb.run_command(shlex.join([sys.executable, "-c", code]))
    assert (r.exit_code, r.stdout.strip(), r.stderr.strip()) == (3, "out", "err")


def test_workspace_tools_uses_the_sandbox_workspace(tmp_path):
    sb = UnsafeLocalSandbox(tmp_path)
    reg = workspace_tools(tmp_path, sb)
    names = {s["function"]["name"] for s in reg.specs()}
    assert names == {"read_file", "list_dir", "grep", "write_file", "edit_file", "shell"}
    reg.get("write_file").run({"path": "x.txt", "content": "hi"})
    assert (tmp_path / "x.txt").read_text() == "hi"


def test_workspace_tools_without_workspace_fails_loudly(tmp_path):
    with pytest.raises(TypeError, match="workspace"):
        workspace_tools(tmp_path, RecordingSandbox())
