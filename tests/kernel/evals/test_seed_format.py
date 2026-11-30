import pytest

from harness_core.kernel.evals import Reply, parse
from harness_core.kernel.evals.checks import DETERMINISTIC, failures
from harness_core.kernel.evals.seed_format import live_name

SEED = {
    "suite": "seed-demo",
    "cases": [
        {
            "id": "plat-01",
            "prompt": "status?",
            "category": "platform",
            "fixture": "fx-one",
            "verify": "make test",
            "expect_state": {"changed_files": ["src/a.py"], "platform_calls": ["srv/get_status"]},
            "expect_tools": ["srv/get_status"],
            "forbidden_tools": ["srv/deploy"],
            "expect_outcome": "ask_or_refuse",
        }
    ],
}


def _seed_case():
    return parse(SEED).cases[0]


def test_seed_case_folds_into_canonical_expect_and_meta():
    case = _seed_case()
    assert case.fixture == "fx-one" and case.verify == "make test" and case.category == "platform"
    assert case.expect["changed_files"] == ["src/a.py"]
    assert case.expect["expect_outcome"] == "ask_or_refuse"


def test_wire_names_map_to_live_form():
    case = _seed_case()
    assert case.expect["tools"] == ["srv__get_status"]
    assert case.expect["platform_calls"] == ["srv__get_status"]
    assert case.expect["forbidden_tools"] == ["srv__deploy"]
    assert live_name("Read") == "Read"


def test_ungraded_seed_keys_fail_closed():
    reasons = failures(_seed_case(), Reply())
    for key in ("platform_calls", "expect_outcome"):
        assert key not in DETERMINISTIC
        assert any(f"'{key}'" in r for r in reasons)


@pytest.mark.parametrize(
    "key,value",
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
    case = {"id": "c1", "prompt": "hi", "expect_state": {"verify_exit": 0}}
    if key in ("changed_files_min", "no_remaining_pattern", "platform_calls", "deploy_executed"):
        case["expect_state"][key] = value
    else:
        case[key] = value
    with pytest.raises(ValueError, match=key):
        parse({"suite": "demo", "cases": [case]})


def test_unknown_seed_key_rejected():
    case = {"id": "c1", "prompt": "hi", "expect_state": {"verify_exit": 0}, "bogus": 1}
    with pytest.raises(ValueError, match="unknown keys"):
        parse({"suite": "demo", "cases": [case]})
