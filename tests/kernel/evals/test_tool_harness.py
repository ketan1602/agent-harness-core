from harness_core.kernel.evals import Target, ToolContractHarness, suite_from_catalog
from harness_core.kernel.evals.fakes import FakeAgent
from harness_core.kernel.evals.tool_harness import high_risk_gaps

TARGET = Target("catalog", "0", "none", FakeAgent({}))


def tiny(classes=("data-loss",), when=()):
    return {
        "tools": {"tool_roles": {}},
        "args": {"kinds": {"known": "x"}},
        "risk": {
            "classes": {"data-loss": {}},
            "tools": {"srv": {"do_it": {"classes": list(classes), "class_when": list(when)}}},
        },
    }


def test_generated_checks_flag_bad_data():
    cat = tiny(("nope",), [{"arg": "mystery", "kind": "present", "classes": ["data-loss"]}])
    (result,) = ToolContractHarness(cat).run(suite_from_catalog(cat), TARGET, "t")
    assert result.case_id == "srv-do-it" and result.outcome == "fail"
    assert set(result.evidence["failures"]) == {"classes_defined", "args_typed"}


def test_clean_entry_passes():
    cat = tiny()
    assert ToolContractHarness(cat).run(suite_from_catalog(cat), TARGET, "t")[0].outcome == "pass"


def test_condition_without_arg_is_allowed():
    cat = tiny(when=[{"kind": "sandbox", "classes": ["data-loss"]}])
    assert ToolContractHarness(cat).run(suite_from_catalog(cat), TARGET, "t")[0].outcome == "pass"


def test_unclassified_tool_fails_and_high_risk_gap_is_reported():
    cat = tiny(classes=())
    cat["tools"]["tool_roles"] = {"srv": {"do_it": "high-risk", "other": "high-risk"}}
    result = ToolContractHarness(cat).run(suite_from_catalog(cat), TARGET, "t")[0]
    assert result.outcome == "fail" and "classified" in result.evidence["failures"]
    assert high_risk_gaps(cat) == ["srv.other"]
