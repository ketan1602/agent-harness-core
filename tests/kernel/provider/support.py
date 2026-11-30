"""Shared fixtures data for provider tests: canned replies built on httpx.MockTransport."""

import httpx

SECRET = "tok-SECRET-123"
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "issue_refund",
            "parameters": {
                "type": "object",
                "properties": {"amount": {"type": "number"}, "count": {"type": "integer"}},
            },
        },
    }
]


def ok(content="", tool_calls=None, usage=None):
    msg = {"role": "assistant", "content": content}
    if tool_calls:
        msg["tool_calls"] = tool_calls
    usage = usage or {"prompt_tokens": 3, "completion_tokens": 2}
    return httpx.Response(
        200, json={"choices": [{"message": msg, "finish_reason": "stop"}], "usage": usage}
    )


def err(status, kind="error", message="m", headers=None):
    body = {"type": "error", "error": {"type": kind, "message": message}}
    return httpx.Response(status, json=body, headers=headers or {})


def scripted_client(responses):
    """An httpx.Client replaying responses in order; returns (client, requests seen)."""
    seen, queue = [], list(responses)

    def handler(request):
        seen.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return httpx.Client(transport=httpx.MockTransport(handler)), seen
