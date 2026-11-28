"""Same table of cases through decide() and through a live OPA server running policy/rego/.

Skipped unless HARNESS_OPA_TEST_URL is set, e.g. http://127.0.0.1:PORT/v1/data/harness/policy/decision
(an OPA server started with `opa run --server` on the rego directory). No default URL.
"""

import os

import pytest

from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.policy import OpaPolicy, Rule, RuleSet, decide
from harness_core.kernel.policy.opa import rules_input

from .support import READ, file_call, risk_of, sh

httpx = pytest.importorskip("httpx")
URL = os.environ.get("HARNESS_OPA_TEST_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="HARNESS_OPA_TEST_URL not set (needs a live OPA)")


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x")
    (tmp_path / ".env").write_text("SECRET=1")
    (tmp_path / ".git").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / ".env")
    (tmp_path / "gitlink").symlink_to(tmp_path / ".git")
    (tmp_path / ".git" / "config").write_text("c")
    (tmp_path / "outlink").symlink_to("/etc")
    return tmp_path


def rules(ws, **kw):
    kw.setdefault("deny_paths", (".env*", ".git"))
    return RuleSet(
        allow=[
            Rule("shell", ("cat",)),
            Rule("shell", ("git", "status")),
            Rule("shell", ("rm",)),
            Rule("read_file"),
        ],
        root=ws,
        **kw,
    )


# (id, call, expected). Expected is asserted for BOTH engines, so parity is measured, not assumed.
CASES = [
    ("unknown-tool", ToolCall(id="c", name="other", arguments={}), "deny"),
    ("unlisted-program", sh("ls"), "deny"),
    ("irreversible-asks", sh("rm", "src/a.py"), "ask"),
    ("allowed-git-status", sh("git", "status"), "allow"),
    ("allowed-cat", sh("cat", "src/a.py"), "allow"),
    ("chain-andand", sh("git", "status", "&&", "rm", "-rf", "x"), "ask"),
    ("embedded-semicolon", sh("git", "status", "a;rm x"), "ask"),
    ("semicolon-in-prefix", sh("git", "status;rm x"), "deny"),
    ("cmdstring-argv0", sh("git status && rm -rf x"), "deny"),
    ("dot-slash-argv0", sh("./git", "status"), "deny"),
    *[
        (f"denied-{a}", sh("cat", a), "deny")
        for a in [".env", "./.env", "src/../.env", ".ENV", "--file=.env", ".env.local"]
    ],
    ("dotdot-escape", sh("cat", "../outside"), "deny"),
    ("absolute-escape", sh("cat", "/etc/passwd"), "deny"),
    ("deep-dotdot-escape", sh("cat", "src/../../x"), "deny"),
    ("file-tool-denied", file_call(path=".env"), "deny"),
    ("file-tool-ok", file_call(path="src/a.py"), "allow"),
    ("file-tool-escape", file_call(path="../x"), "deny"),
    ("paths-list-denied", file_call(paths=["src/a.py", ".git"]), "deny"),
    ("nul-byte", sh("cat", "a\x00b"), "deny"),
]
# Formerly gaps (Rego could not touch the filesystem); closed by the ADR 0005 split: Python resolves, Rego enforces.
CASES += [
    ("symlink-to-denied-file", sh("cat", "link"), "deny"),
    ("symlink-to-denied-dir", sh("cat", "gitlink/config"), "deny"),
    ("glob-expands-to-denied", sh("cat", ".e*"), "deny"),
    ("glob-question-mark", sh("cat", ".en?"), "deny"),
    ("glob-char-class", sh("cat", ".[e]nv"), "deny"),
    ("glob-char-class-negated-ok", sh("cat", "src/[!b].py"), "allow"),
    ("glob-char-class-src", sh("cat", "s[r]c/a.py"), "allow"),
    ("glob-recursive-hits-git", sh("cat", "**/config"), "deny"),
    ("symlink-escape", sh("cat", "outlink"), "deny"),
]


def opa(ws, **kw):
    return OpaPolicy(URL, httpx.Client(), rules=rules(ws, **kw))


@pytest.mark.parametrize(("name", "call", "expected"), CASES, ids=[c[0] for c in CASES])
def test_python_and_rego_agree(ws, name, call, expected):
    risk = risk_of(call)
    assert decide(rules(ws), call, risk) == expected
    assert opa(ws).decide(call, risk) == expected


def test_deny_rule_overrides_allow_in_both(ws):
    extra = {"deny": [Rule("shell", ("git", "status"))]}
    assert decide(rules(ws, **extra), sh("git", "status"), READ) == "deny"
    assert opa(ws, **extra).decide(sh("git", "status"), READ) == "deny"


def test_ask_rule_asks_in_both(ws):
    rs = RuleSet(ask=[Rule("read_file")], root=ws)
    call = file_call(path="src/a.py")
    assert decide(rs, call, READ) == "ask"
    assert OpaPolicy(URL, httpx.Client(), rules=rs).decide(call, READ) == "ask"


# deny patterns containing "/" (matched against the trailing path components, as PurePosixPath.match does)
SLASH = [
    ("slash-suffix-denied", ("src/secret*",), sh("cat", "src/secret.txt"), "deny"),
    ("slash-suffix-via-symlink", ("src/secret*",), sh("cat", "srclink"), "allow"),
    ("slash-suffix-other-dir-ok", ("src/secret*",), sh("cat", "docs/secret.txt"), "allow"),
    ("slash-nested-denied", ("a/b",), sh("cat", "a/b/c"), "deny"),
    ("slash-case-folded", ("src/SECRET*",), sh("cat", "src/secret.txt"), "deny"),
    ("slash-glob-deep", ("src/*/key",), sh("cat", "src/x/key"), "deny"),
    ("slash-absolute-pattern", ("/src",), sh("cat", "src/a.py"), "allow"),
]


@pytest.mark.parametrize(("name", "patterns", "call", "expected"), SLASH, ids=[c[0] for c in SLASH])
def test_slash_patterns_agree(ws, name, patterns, call, expected):
    for d in ("secrets", "docs"):
        (ws / d).mkdir(exist_ok=True)
    (ws / "src" / "secret.txt").write_text("s")
    (ws / "docs" / "secret.txt").write_text("s")
    (ws / "a" / "b").mkdir(parents=True, exist_ok=True)
    (ws / "a" / "b" / "c").write_text("x")
    (ws / "src" / "x").mkdir(exist_ok=True)
    (ws / "src" / "x" / "key").write_text("k")
    (ws / "srclink").symlink_to(ws / "docs" / "secret.txt")
    assert decide(rules(ws, deny_paths=patterns), call, READ) == expected
    assert opa(ws, deny_paths=patterns).decide(call, READ) == expected


def test_missing_resolved_paths_fail_closed(ws):
    body = {
        "input": {
            "tool": "shell",
            "arguments": {"argv": ["cat", "src/a.py"]},
            "risk": "read",
            "rules": rules_input(rules(ws)),
        }
    }
    assert httpx.post(URL, json=body).json()["result"] == "deny"


def test_residual_gap_brace_patterns_are_stricter_in_rego(ws):
    """Residual: Rego glob treats {a,b} as alternation, fnmatch does not. Rego denies where decide() allows (fail-safe direction)."""
    call = sh("cat", "src/a.py")
    assert decide(rules(ws, deny_paths=("{src,zzz}",)), call, READ) == "allow"
    assert opa(ws, deny_paths=("{src,zzz}",)).decide(call, READ) == "deny"
