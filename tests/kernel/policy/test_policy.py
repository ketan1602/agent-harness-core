import os

import pytest

from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.policy import Rule, RuleSet, TierPolicy, decide

from .support import IRR, READ, REV, risk_of, sh


def verdict(policy, call):
    return policy.decide(call, risk_of(call))


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x")
    (tmp_path / ".env").write_text("SECRET=1")
    (tmp_path / ".git").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / ".env")
    return tmp_path


def policy(ws, **kw):
    allow = [Rule("shell", ("cat",)), Rule("shell", ("git", "status")), Rule("shell", ("rm",))]
    return TierPolicy(allow=[*allow, "read_file"], deny_paths=[".env*", ".git"], root=ws, **kw)


def test_default_deny_and_unlisted_shell_program(ws):
    p = policy(ws)
    assert p.decide(ToolCall(id="c", name="other", arguments={}), READ) == "deny"
    assert verdict(p, sh("ls")) == "deny"  # shell allowed only for listed programs


def test_allow_rule_does_not_beat_irreversible_floor(ws):
    assert verdict(policy(ws), sh("rm", "src/a.py")) == "ask"


def test_irreversible_tier_asks_even_without_shell_syntax(ws):
    call = ToolCall(id="c", name="read_file", arguments={"path": "src/a.py"})
    assert policy(ws).decide(call, IRR) == "ask"
    assert policy(ws).decide(call, REV) == "allow"


def test_allow_listed_read_is_allowed(ws):
    assert verdict(policy(ws), sh("git", "status")) == "allow"
    assert verdict(policy(ws), sh("cat", "src/a.py")) == "allow"


def test_deny_overrides_allow(ws):
    p = policy(ws, deny=[Rule("shell", ("git", "status"))])
    assert verdict(p, sh("git", "status")) == "deny"


def test_chained_command_under_prefix_allow_is_asked_not_allowed(ws):
    assert verdict(policy(ws), sh("git", "status", "&&", "rm", "-rf", "x")) == "ask"
    assert verdict(policy(ws), sh("git", "status", "a;rm x")) == "ask"
    assert verdict(policy(ws), sh("git", "status;rm x")) == "deny"  # not the listed prefix


def test_command_line_string_in_argv0_never_matches_a_prefix_rule(ws):
    assert verdict(policy(ws), sh("git status && rm -rf x")) == "deny"
    assert verdict(policy(ws), sh("./git", "status")) == "deny"  # argv[0] compared exactly


@pytest.mark.parametrize(
    "arg", [".env", "./.env", "src/../.env", ".e*", ".ENV", "link", "--file=.env", ".env.local"]
)
def test_denied_path_bypasses(ws, arg):
    assert verdict(policy(ws), sh("cat", arg)) == "deny"


def test_dotdot_and_absolute_escape_denied(ws):
    assert verdict(policy(ws), sh("cat", "../outside")) == "deny"
    assert verdict(policy(ws), sh("cat", "/etc/passwd")) == "deny"
    assert verdict(policy(ws), sh("cat", "src/../../x")) == "deny"


def test_directory_symlink_into_denied_dir(ws):
    os.symlink(ws / ".git", ws / "gitlink")
    assert verdict(policy(ws), sh("cat", "gitlink/config")) == "deny"


def test_path_argument_of_file_tool_is_checked(ws):
    p = policy(ws)
    denied = ToolCall(id="c", name="read_file", arguments={"path": ".env"})
    allowed = ToolCall(id="c", name="read_file", arguments={"path": "src/a.py"})
    assert p.decide(denied, READ) == "deny"
    assert p.decide(allowed, READ) == "allow"


def test_ask_rule_asks_even_for_read(ws):
    p = TierPolicy(ask=["read_file"], root=ws)
    call = ToolCall(id="c", name="read_file", arguments={"path": "src/a.py"})
    assert p.decide(call, READ) == "ask"


def test_nul_byte_path_is_denied(ws):
    assert verdict(policy(ws), sh("cat", "a\x00b")) == "deny"


def test_decide_is_pure_function_over_ruleset(ws):
    rules = RuleSet(allow=[Rule("shell", ("cat",))], root=ws)
    assert decide(rules, sh("cat", "src/a.py"), READ) == "allow"
    assert decide(RuleSet(), sh("cat", "src/a.py"), READ) == "deny"


def test_tier_policy_without_root_skips_path_checks():
    p = TierPolicy(allow=["read_file"], deny_paths=[".env"])
    call = ToolCall(id="c", name="read_file", arguments={"path": ".env"})
    assert p.decide(call, READ) == "allow"
