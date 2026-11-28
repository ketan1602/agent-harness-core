"""Fail-closed loading: missing sections, unknown keys and bad files never load; examples load."""

import pytest

from harness_core.kernel.profile_spec import (
    ProfileLoadError,
    ProfileRejected,
    lint,
    load_profile,
    parse_profile,
)
from tests.kernel.profile_spec.support import PROFILES, build

REQUIRED = [
    "contract_version",
    "name",
    "owner",
    "purpose_and_scope",
    "model",
    "tools",
    "permissions",
    "sandbox",
    "loop_limits",
    "verification",
    "stop_conditions",
    "escalation",
    "eval_cases",
    "online_eval",
]


def test_example_profiles_load_clean():
    for name in ("deployment", "coding"):
        assert load_profile(PROFILES / f"{name}.yaml").name == name


@pytest.mark.parametrize("section", REQUIRED)
def test_missing_required_section_does_not_load(tmp_path, section):
    with pytest.raises(ProfileLoadError):
        parse_profile(build(tmp_path, drop=[section]))


def test_unknown_top_level_key_is_rejected(tmp_path):
    with pytest.raises(ProfileLoadError):
        parse_profile(build(tmp_path, lambda d: d.update(disable_trace=True)))


def test_unknown_nested_key_is_rejected(tmp_path):
    """A typo inside a section must never silently loosen anything."""
    with pytest.raises(ProfileLoadError):
        parse_profile(build(tmp_path, lambda d: d["sandbox"].update(scrub_credentails=False)))
    with pytest.raises(ProfileLoadError):
        parse_profile(build(tmp_path, lambda d: d["loop_limits"].update(max_step=1)))


def test_bad_yaml_shapes_and_missing_file_do_not_load(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("- just\n- a list\n")
    with pytest.raises(ProfileLoadError):
        parse_profile(bad)
    with pytest.raises(ProfileLoadError):
        parse_profile(tmp_path / "missing.yaml")


def test_permissions_default_other_than_deny_loads_but_is_reported(tmp_path):
    p = parse_profile(build(tmp_path, lambda d: d["permissions"].update(default="allow")))
    assert p.permissions.default == "allow"
    assert any("must be 'deny'" in v.message for v in lint(p))


def test_load_profile_rejects_violations(tmp_path):
    with pytest.raises(ProfileRejected) as e:
        load_profile(build(tmp_path, lambda d: d["permissions"].update(default="allow")))
    assert e.value.violations


def test_hook_chain_must_lead_with_core_hooks(tmp_path):
    with pytest.raises(ProfileLoadError):
        parse_profile(build(tmp_path, lambda d: d.update(hooks={"chain": ["scrubbing", "trace"]})))
    ok = parse_profile(
        build(tmp_path, lambda d: d.update(hooks={"chain": ["trace", "scrubbing", "extra"]}))
    )
    assert ok.hooks.chain[:2] == ["trace", "scrubbing"]
