import json

import structlog

from harness_core.kernel.protocols import Provider
from harness_core.kernel.provider import OpenAICompatProvider

from .support import SECRET, TOOLS, ok

MSG = [{"role": "user", "content": "SECRET-PROMPT"}]


def call(name, args):
    return [{"id": "c1", "function": {"name": name, "arguments": json.dumps(args)}}]


def test_satisfies_kernel_provider_protocol(make):
    provider, _, _ = make([ok("hi")])
    p: Provider = provider
    assert isinstance(p, OpenAICompatProvider) and callable(p.complete)


def test_request_shape(make):
    provider, seen, _ = make([ok("hi")], max_tokens=10)
    provider.complete(MSG, [TOOLS[0]["function"]])
    body = json.loads(seen[0].content)
    assert seen[0].url.path == "/v1/chat/completions"
    assert body["temperature"] == 0 and body["max_tokens"] == 2048
    assert body["tools"][0]["type"] == "function" and "stream_options" not in body


def test_reply_shape(make):
    provider, _, _ = make([ok("hi")])
    r = provider.complete(MSG, [])
    assert set(r) == {
        "message",
        "content",
        "tool_calls",
        "finish_reason",
        "usage",
        "normalizations",
    }
    assert r["finish_reason"] == "stop" and r["tool_calls"] == [] and r["normalizations"] == []


def test_usage_mapping_tokens_only(make):
    provider, _, _ = make([ok("a")])
    assert provider.complete(MSG, [])["usage"] == {"tokens_in": 3, "tokens_out": 2}


def test_usage_cost_when_reported_and_summed(make):
    u = {"prompt_tokens": 5, "completion_tokens": 1, "cost": 0.25}
    provider, _, _ = make([ok("bad", usage=u), ok("{}", usage=u)], final_check=lambda t: t == "{}")
    assert provider.complete(MSG, [])["usage"] == {"tokens_in": 10, "tokens_out": 2, "cost": 0.5}


def test_quirk_functions_prefix(make):
    provider, _, _ = make([ok(tool_calls=call("functions.issue_refund", {"amount": 1.0}))])
    r = provider.complete(MSG, TOOLS)
    assert r["tool_calls"][0]["name"] == "issue_refund"
    assert r["normalizations"] == ["tool_name_namespace"]


def test_quirk_numeric_string(make):
    provider, _, _ = make([ok(tool_calls=call("issue_refund", {"amount": "150", "count": "3"}))])
    r = provider.complete(MSG, TOOLS)
    assert r["tool_calls"][0]["arguments"] == {"amount": 150.0, "count": 3}
    assert r["normalizations"] == ["numeric_string"] * 2


def test_quirk_two_json_objects(make):
    provider, _, _ = make([ok('{"a": 1} {"b": 2}')])
    r = provider.complete(MSG, [])
    assert r["content"] == '{"a": 1}' and r["normalizations"] == ["first_json_object"]


def test_unknown_tool_stays_unknown(make):
    provider, _, _ = make([ok(tool_calls=call("functions.nope", {"x": "5"}))])
    r = provider.complete(MSG, TOOLS)
    assert r["tool_calls"][0]["name"] == "nope" and r["tool_calls"][0]["arguments"] == {"x": "5"}


def test_repair_retry_capped_at_one(make):
    provider, seen, _ = make(
        [ok("prose"), ok("still prose"), ok("never")], final_check=lambda t: t.startswith("{")
    )
    r = provider.complete(MSG, [])
    assert len(seen) == 2 and r["content"] == "still prose"


def test_repair_retry_succeeds(make):
    provider, seen, _ = make([ok("prose"), ok('{"ok": true}')], final_check=lambda t: t[:1] == "{")
    assert provider.complete(MSG, [])["content"] == '{"ok": true}' and len(seen) == 2


def test_logs_have_no_content_or_token(make):
    provider, _, _ = make([ok("REPLY-TEXT")])
    with structlog.testing.capture_logs() as logs:
        provider.complete(MSG, [])
    text = repr(logs)
    assert "REPLY-TEXT" not in text and "SECRET-PROMPT" not in text and SECRET not in text


def test_second_call_sends_wire_format_history(make):
    history = [
        {"role": "user", "content": "go"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"id": "c1", "name": "issue_refund", "arguments": {"amount": 5}}],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "ok", "is_error": False},
    ]
    provider, seen, _ = make([ok("first"), ok("second")])
    provider.complete(history[:1], TOOLS)
    provider.complete(history, TOOLS)
    body = json.loads(seen[1].content)
    calls = [c for m in body["messages"] for c in m.get("tool_calls", [])]
    assert calls and all(c["type"] == "function" for c in calls)
    assert all(isinstance(c["function"]["arguments"], str) for c in calls)
    assert all("is_error" not in m for m in body["messages"])
    assert history[1]["tool_calls"][0]["arguments"] == {"amount": 5}
