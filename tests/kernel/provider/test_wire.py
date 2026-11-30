import copy
import json

import pytest

from harness_core.kernel.provider import to_wire

INTERNAL = [
    {"role": "system", "content": "s"},
    {"role": "user", "content": "refund 5"},
    {
        "role": "assistant",
        "content": "",
        "tool_calls": [{"id": "c1", "name": "refund", "arguments": {"b": 2, "a": 1}}],
    },
    {"role": "tool", "tool_call_id": "c1", "content": "done", "is_error": False},
]
WIRE_CALL = {
    "id": "c1",
    "type": "function",
    "function": {"name": "refund", "arguments": '{"a": 1, "b": 2}'},
}


def test_internal_to_wire():
    out = to_wire(INTERNAL)
    assert out[2] == {"role": "assistant", "content": None, "tool_calls": [WIRE_CALL]}
    assert out[3] == {"role": "tool", "tool_call_id": "c1", "content": "done"}
    assert out[:2] == INTERNAL[:2]


def test_idempotent():
    once = to_wire(INTERNAL)
    assert to_wire(once) == once


def test_is_error_and_other_keys_dropped():
    out = to_wire([{"role": "tool", "tool_call_id": "c", "content": "x", "is_error": True, "z": 1}])
    assert out == [{"role": "tool", "tool_call_id": "c", "content": "x"}]


def test_string_arguments_untouched_dict_becomes_json_string():
    calls = [
        {"id": "1", "name": "f", "arguments": '{"k":  1}'},
        {"id": "2", "name": "g", "arguments": {"k": 1}},
    ]
    out = to_wire([{"role": "assistant", "content": None, "tool_calls": calls}])
    args = [c["function"]["arguments"] for c in out[0]["tool_calls"]]
    assert args == ['{"k":  1}', json.dumps({"k": 1})]


def test_caller_messages_not_mutated():
    before = copy.deepcopy(INTERNAL)
    out = to_wire(INTERNAL)
    assert INTERNAL == before and out is not INTERNAL
    out[2]["tool_calls"][0]["id"] = "changed"
    assert INTERNAL == before


def test_assistant_text_without_tool_calls_unchanged():
    msg = {"role": "assistant", "content": "hello"}
    assert to_wire([msg]) == [msg]


def test_assistant_with_text_and_tool_calls_keeps_text():
    msg = {"role": "assistant", "content": "ok", "tool_calls": [{"id": "1", "name": "f"}]}
    out = to_wire([msg])[0]
    assert out["content"] == "ok" and out["tool_calls"][0]["function"]["arguments"] == "{}"


def test_name_kept_on_user_message():
    assert to_wire([{"role": "user", "content": "x", "name": "n"}])[0]["name"] == "n"


def test_unknown_role_fails_loudly_without_content():
    with pytest.raises(ValueError, match="oracle") as e:
        to_wire([{"role": "oracle", "content": "SECRET-CONTENT"}])
    assert "SECRET-CONTENT" not in str(e.value)
