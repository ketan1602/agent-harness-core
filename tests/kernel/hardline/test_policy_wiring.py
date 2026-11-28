"""TierPolicy reports what the executor enforces: deny for hardline, ask for dangerous."""

import pytest

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.policy import TierPolicy

from .helpers import named, shell, shell_str, sql

REV, IRR, READ = RiskTier.REVERSIBLE_WRITE, RiskTier.IRREVERSIBLE_WRITE, RiskTier.READ
CALLS = [
    (shell("rm", "-rf", "/"), "deny"),
    (shell_str("rm -rf ~"), "deny"),
    (sql("DROP DATABASE x"), "deny"),
    (named("delete_database"), "deny"),
    (shell("git", "push"), "ask"),
    (shell("rm", "-rf", "./build"), "ask"),
    (sql("DROP TABLE t"), "ask"),
    (shell("ls", "-la"), "allow"),
    (sql("SELECT 1"), "allow"),
]


@pytest.mark.parametrize(("call", "expected"), CALLS)
def test_tier_policy_applies_both_lists(call, expected):
    policy = TierPolicy(allow=[call.name])
    assert policy.decide(call, REV) == expected


def test_hardline_denies_even_with_an_ask_rule():
    assert TierPolicy(ask=["shell"]).decide(shell("rm", "-rf", "/"), REV) == "deny"


def test_dangerous_with_an_ask_rule_stays_ask():
    assert TierPolicy(ask=["shell"]).decide(shell("git", "push"), REV) == "ask"


def test_default_deny_and_deny_rules_are_unchanged():
    assert TierPolicy().decide(shell("ls"), REV) == "deny"
    assert TierPolicy(allow=["shell"], deny=["shell"]).decide(shell("git", "push"), REV) == "deny"


def test_irreversible_floor_still_asks():
    assert TierPolicy(allow=["shell"]).decide(shell("ls"), IRR) == "ask"
