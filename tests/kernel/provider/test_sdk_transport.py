import builtins
import json
import sys

import httpx
import pytest

from harness_core.kernel.provider import (
    ChatClient,
    ConfigError,
    OpenAICompatProvider,
    ProviderError,
    SdkTransport,
    build_transport,
)
from harness_core.kernel.provider.transport import httpx_transport

from .support import err, ok, scripted_client

openai = pytest.importorskip("openai", reason="needs the optional `openai` extra")

MSG = [{"role": "user", "content": "hi"}]
BODY = {"model": "m", "messages": MSG, "max_tokens": 2048}
ENV = {"LLM_API_KEY": "key-VALUE-1", "LLM_BASE_URL": "https://llm.test/v1", "LLM_MODEL": "m"}
CALLS = [{"id": "c1", "type": "function", "function": {"name": "f", "arguments": "{}"}}]


def sdk(responses, token=lambda: "tok-1"):
    http, seen = scripted_client(responses)
    client = openai.OpenAI(
        api_key="x", base_url="https://llm.test/v1", http_client=http, max_retries=0
    )
    return SdkTransport("https://llm.test/v1", token, client=client), seen


def test_success_shape_parity_with_httpx_transport():
    transport, seen = sdk([ok("hello", CALLS)])
    plain, _ = scripted_client([ok("hello", CALLS)])
    via_sdk = transport(BODY)
    via_httpx = httpx_transport(plain, "https://llm.test/v1/chat/completions", lambda: "t")(BODY)
    assert str(seen[0].url) == "https://llm.test/v1/chat/completions"
    assert json.loads(seen[0].content)["max_tokens"] == 2048
    for data in (via_sdk, via_httpx):
        choice = data["choices"][0]
        assert choice["message"]["content"] == "hello" and choice["finish_reason"] == "stop"
        assert choice["message"]["tool_calls"][0]["function"]["name"] == "f"
        assert data["usage"]["prompt_tokens"] == 3 and data["usage"]["completion_tokens"] == 2


def test_token_source_called_per_request():
    tokens = iter(["t1", "t2"])
    transport, seen = sdk([ok("a"), ok("b")], token=lambda: next(tokens))
    transport(BODY)
    transport(BODY)
    assert [r.headers["authorization"] for r in seen] == ["Bearer t1", "Bearer t2"]


@pytest.mark.parametrize(
    "response,kind",
    [
        (err(429, headers={"retry-after": "7"}), "rate_limit"),
        (err(401), "auth"),
        (err(403), "forbidden"),
        (err(400, message="maximum context length exceeded"), "context_overflow"),
        (err(400, message="bad field"), "bad_request"),
        (err(502), "provider_unreachable"),
        (err(500), "unknown"),
        (httpx.ReadTimeout("t"), "timeout"),
        (httpx.ConnectError("c"), "provider_unreachable"),
        (httpx.Response(200, json={"choices": []}), "malformed_response"),
    ],
)
def test_error_mapping(response, kind):
    transport, _ = sdk([response])
    with pytest.raises(ProviderError) as e:
        transport(BODY)
    assert e.value.kind == kind


def test_rate_limit_honours_retry_after_and_errors_carry_no_body():
    transport, _ = sdk([err(429, message="BODY-ECHO", headers={"retry-after": "7"})])
    with pytest.raises(ProviderError) as e:
        transport(BODY)
    assert e.value.retry_after == 7.0 and "BODY-ECHO" not in str(e.value) + repr(e.value)
    assert e.value.__cause__ is None and e.value.__suppress_context__


def test_provider_retries_through_sdk_transport():
    transport, seen = sdk([err(502), ok("done")])
    sleeps = []
    from harness_core.kernel.provider import RetryPolicy

    provider = OpenAICompatProvider(
        "u", lambda: "t", "m", transport=transport, retry=RetryPolicy(sleep=sleeps.append)
    )
    assert provider.complete(MSG, [])["content"] == "done" and len(seen) == 2 and sleeps == [1.0]


def test_missing_openai_package_is_config_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "openai", None)
    with pytest.raises(ConfigError, match="openai"):
        build_transport("openai", "https://llm.test/v1", lambda: "t")
    real = builtins.__import__

    def blocked(name, *a, **k):
        if name == "openai":
            raise ImportError(name)
        return real(name, *a, **k)

    monkeypatch.delitem(sys.modules, "openai")
    monkeypatch.setattr(builtins, "__import__", blocked)
    with pytest.raises(ConfigError, match="install openai"):
        SdkTransport("u", lambda: "t")


@pytest.mark.parametrize("build", [ChatClient.from_env, OpenAICompatProvider.from_env])
def test_unknown_transport_is_config_error(build):
    with pytest.raises(ConfigError) as e:
        build(env={**ENV, "LLM_TRANSPORT": "carrier-pigeon"})
    assert "LLM_TRANSPORT" in str(e.value) and "httpx" in str(e.value) and "openai" in str(e.value)
    assert "carrier-pigeon" not in str(e.value)


@pytest.mark.parametrize("build", [ChatClient.from_env, OpenAICompatProvider.from_env])
@pytest.mark.parametrize(
    "value,kind", [(None, "httpx"), ("", "httpx"), ("httpx", "httpx"), ("openai", "SdkTransport")]
)
def test_from_env_selects_transport(build, value, kind):
    env = ENV if value is None else {**ENV, "LLM_TRANSPORT": value}
    sent = build(env=env)._send
    assert (type(sent).__name__ == "SdkTransport") == (kind == "SdkTransport")
