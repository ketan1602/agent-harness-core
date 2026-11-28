"""One lint test per registered rule."""

import pytest

from harness_core.kernel.profile_spec import RULES, ProfileLoadError, parse_profile
from tests.kernel.profile_spec.support import build, rules_hit


def test_every_rule_registered():
    assert set(RULES) == {
        "write-tools-need-rollback",
        "irreversible-needs-approval-policy",
        "undefined-tool-in-permission",
        "eval-cases",
        "online-eval",
        "contract-version",
        "floor-loosened",
    }


def test_rule_write_tools_need_rollback(tmp_path):
    assert "write-tools-need-rollback" in rules_hit(tmp_path, drop=["rollback"])
    assert "write-tools-need-rollback" in rules_hit(
        tmp_path, lambda d: d["rollback"].update(test=" ")
    )


def test_rule_irreversible_needs_approval_policy(tmp_path):
    def m(d):
        d["tools"].append({"name": "drop_db", "risk_tier": "irreversible_write"})
        d.pop("approval_policy")

    assert "irreversible-needs-approval-policy" in rules_hit(tmp_path, m)


def test_rule_undefined_tool_in_permission(tmp_path):
    def m(d):
        d["permissions"]["rules"].append({"tool": "ghost", "action": "allow"})

    assert "undefined-tool-in-permission" in rules_hit(tmp_path, m)


def test_rule_eval_cases(tmp_path):
    assert "eval-cases" in rules_hit(tmp_path, lambda d: d.update(eval_cases=[]))
    assert "eval-cases" in rules_hit(tmp_path, lambda d: d.update(eval_cases=[{"name": "ok_case"}]))


@pytest.mark.parametrize(
    ("online_eval", "flagged"),
    [
        ({"sample_rate": 0}, True),
        ({"sample_rate": 0.04, "always_sample": ["denied_by_policy"]}, True),  # below baseline
        ({"sample_rate": 0.10, "always_sample": []}, True),  # rate alone is not enough
        ({"sample_rate": 0, "always_sample": ["denied_by_policy"]}, True),  # list alone neither
        ({"sample_rate": 0.05, "always_sample": ["denied_by_policy"]}, False),
    ],
)
def test_rule_online_eval(tmp_path, online_eval, flagged):
    hit = rules_hit(tmp_path, lambda d: d.update(online_eval=online_eval))
    assert ("online-eval" in hit) is flagged


def test_online_eval_section_is_required(tmp_path):
    with pytest.raises(ProfileLoadError):
        parse_profile(build(tmp_path, drop=["online_eval"]))


def test_rule_contract_version(tmp_path):
    assert "contract-version" in rules_hit(tmp_path, lambda d: d.update(contract_version=99))


def test_duplicate_rule_id_is_refused():
    from harness_core.kernel.profile_spec.lint.registry import rule

    with pytest.raises(ValueError, match="duplicate"):
        rule("eval-cases")(lambda p: [])
