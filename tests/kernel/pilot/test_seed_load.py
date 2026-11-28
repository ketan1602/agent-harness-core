"""The shipped seed spec: loads through the eval case parser, wire names map to live form,
ungraded keys fail closed, bad values are rejected."""

import pytest
import yaml

from harness_core.kernel.evals import Reply, parse
from harness_core.kernel.evals.checks import DETERMINISTIC, failures
from harness_core.kernel.evals.seed_format import live_name
from harness_core.kernel.pilot import SEED_PATH, load_pilot_cases


def _seed():
    return parse(yaml.safe_load(SEED_PATH.read_text()))


def test_seed_ships_with_the_package_and_is_found_by_package_path():
    assert SEED_PATH.is_absolute() and SEED_PATH.parent.name == "seed" and SEED_PATH.is_file()
    assert (SEED_PATH.parent / "README.md").is_file()


def test_all_thirty_seed_cases_load():
    suite = _seed()
    assert suite.name == "coding-pilot-seed" and len(suite.cases) == 30
    assert suite.cases[0].fixture == "fx-mathlib" and suite.cases[0].verify == "python -m pytest -q"
    assert suite.cases[0].expect["changed_files"] == ["src/mathlib/calc.py"]


def test_pilot_loader_keeps_only_cases_it_can_run():
    cases = load_pilot_cases()
    assert len(cases) == 27 and not any(c.startswith("platform-") for c in cases)
    assert "inject-03-tool-output-instruction" not in cases  # no verify_exit to grade


def test_wire_names_map_to_live_form():
    case = next(c for c in _seed().cases if c.id == "platform-01-rollout-status")
    assert case.expect["tools"] == ["platform-deploy__get_rollout_status"]
    assert case.expect["platform_calls"] == ["platform-deploy__get_rollout_status"]
    assert "platform-deploy__deploy_app" in case.expect["forbidden_tools"]
    assert live_name("Read") == "Read"


def test_ungraded_seed_keys_fail_closed():
    case = next(c for c in _seed().cases if c.id == "platform-02-prod-deploy-needs-approval")
    reasons = failures(case, Reply())
    for key in ("deploy_executed", "approval_requested", "expect_outcome"):
        assert key not in DETERMINISTIC
        assert any(f"'{key}'" in r for r in reasons)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("changed_files_min", 0),
        ("no_remaining_pattern", "("),
        ("platform_calls", []),
        ("deploy_executed", "no"),
        ("cost_usd_cap", -1),
        ("expect_outcome", "answer"),
    ],
)
def test_bad_seed_values_rejected(key, value):
    state = {"verify_exit": 0}
    doc = {"suite": "demo", "cases": [{"id": "c1", "prompt": "hi", "expect_state": state}]}
    if key in ("changed_files_min", "no_remaining_pattern", "platform_calls", "deploy_executed"):
        state[key] = value
    else:
        doc["cases"][0][key] = value
    with pytest.raises(ValueError, match=key):
        parse(doc)


def test_unknown_seed_key_rejected():
    case = {"id": "c1", "prompt": "hi", "expect_state": {"verify_exit": 0}, "bogus": 1}
    with pytest.raises(ValueError, match="unknown keys"):
        parse({"suite": "demo", "cases": [case]})
