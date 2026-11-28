"""Floor checks: a profile may tighten a floor, never loosen it."""

import pytest

from harness_core.kernel.profile_spec import lint, parse_profile
from harness_core.kernel.profile_spec.lint.floors import FLOOR_CHECKS
from tests.kernel.profile_spec.support import build, rules_hit


def test_floor_registry_is_complete():
    assert set(FLOOR_CHECKS) == {
        "trace",
        "credential_scrubbing",
        "irreversible_actions",
        "default_deny",
        "hard_limits",
        "verification",
        "approval_integrity",
        "state_protection",
        "idempotency",
    }


def _irreversible_allowed(d):
    d["tools"].append({"name": "drop_db", "risk_tier": "irreversible_write"})
    d["permissions"]["rules"].append({"tool": "drop_db", "action": "allow"})


FLOOR_ATTACKS = {
    "trace": lambda d: d.update(trace_extras={"filter": "tool_result"}),
    "credential_scrubbing": lambda d: d["sandbox"].update(scrub_credentials=False),
    "irreversible_actions": _irreversible_allowed,
    "default_deny": lambda d: d["permissions"].update(default="allow"),
    "hard_limits": lambda d: d["loop_limits"].update(max_steps=10**9),
    "verification": lambda d: d["verification"].update(require=[]),
    "approval_integrity": lambda d: d["approval_policy"].update(allow_self_approval=True),
    "state_protection": lambda d: d.update(context={"protect_state": False}),
    "idempotency": lambda d: d.update(
        retry_policy={"rollout_status": 1, "apply_manifest": 2, "rollback": 1} | {"new_tool": 1}
    ),
}


def test_every_floor_has_an_attack():
    assert set(FLOOR_ATTACKS) == set(FLOOR_CHECKS)


@pytest.mark.parametrize("floor", FLOOR_ATTACKS)
def test_each_floor_cannot_be_loosened(tmp_path, floor):
    p = parse_profile(build(tmp_path, FLOOR_ATTACKS[floor]))
    assert any(f"floor '{floor}'" in v.message for v in lint(p))


def test_non_idempotent_retry_flagged(tmp_path):
    def m(d):
        d["tools"].append({"name": "send", "risk_tier": "reversible_write"})
        d["retry_policy"] = {"send": 2}

    assert "floor-loosened" in rules_hit(tmp_path, m)


def test_unmodified_profile_has_no_violations(tmp_path):
    assert lint(parse_profile(build(tmp_path))) == []
