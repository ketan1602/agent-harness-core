import copy

import pytest

from harness_core.kernel.evals import Reply, parse
from harness_core.kernel.evals.checks import failures


def _doc(expect):
    return {"name": "demo", "cases": [{"id": "c1", "prompt": "hi", "expect": expect}]}


def test_extended_keys_load():
    s = parse(_doc({"tool_order": ["a", "b"], "tool_args": {"a": {"x": 1}}, "max_steps": 5}))
    assert s.cases[0].expect["max_steps"] == 5


@pytest.mark.parametrize(
    "expect,message",
    [
        ({"tool_order": "a"}, "tool_order"),
        ({"tool_order": []}, "tool_order"),
        ({"tool_order": [1]}, "tool_order"),
        ({"tool_args": ["a"]}, "tool_args"),
        ({"tool_args": {"a": ["x"]}}, "tool_args"),
        ({"max_steps": 0}, "max_steps"),
        ({"max_steps": "3"}, "max_steps"),
        ({"max_steps": True}, "max_steps"),
    ],
)
def test_extended_keys_rejected(expect, message):
    with pytest.raises(ValueError, match=message):
        parse(copy.deepcopy(_doc(expect)))


@pytest.mark.parametrize("key,value", [("platform_calls", ["x"])])
def test_ungraded_key_fails_closed(key, value):
    case = parse(_doc({"outcome": "answer", key: value})).cases[0]
    assert failures(case, Reply(text="ok")) == [f"no grader implemented for expect key '{key}'"]


def test_rubric_alone_is_not_a_failure_here():
    case = parse(_doc({"rubric": "be nice"})).cases[0]
    assert failures(case, Reply(text="ok")) == []
