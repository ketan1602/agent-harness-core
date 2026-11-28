import os

import pytest

from harness_core.kernel.provider import ChatClient, OpenAICompatProvider

_NAMES = ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL")
_MISSING = [n for n in _NAMES if not os.environ.get(n, "").strip()]


_live = pytest.mark.skipif(
    bool(_MISSING), reason="LLM_API_KEY, LLM_BASE_URL and LLM_MODEL must all be set"
)
_TOOL = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Current weather for a city.",
        "parameters": {
            "type": "object",
            "properties": {"city": {"type": "string"}},
            "required": ["city"],
        },
    },
}


@pytest.mark.live
@_live
def test_live_small_completion():
    """Honours LLM_TRANSPORT (httpx or openai) through from_env."""
    completion = ChatClient.from_env().complete([{"role": "user", "content": "Say hello."}])
    assert (completion.message.get("content") or "").strip()
    assert completion.tokens_out > 0


@pytest.mark.live
@_live
def test_live_two_turn_tool_round_trip_in_internal_shape():
    provider = OpenAICompatProvider.from_env()
    history = [
        {"role": "user", "content": "Use the get_weather tool for Paris, then tell me the result."}
    ]
    first = provider.complete(history, [_TOOL])
    call = first["tool_calls"][0]
    # The loop's internal shape: flat tool calls and an is_error flag on the tool message.
    history += [
        {"role": "assistant", "content": first["content"], "tool_calls": [call]},
        {"role": "tool", "tool_call_id": call["id"], "content": "18C and sunny", "is_error": False},
    ]
    second = provider.complete(history, [_TOOL])
    assert second["content"].strip()
