import json

import pytest

from harness_core.kernel.provider import (
    ChatClient,
    ConfigError,
    OpenAICompatProvider,
    ProviderError,
    chat_url,
    load_settings,
)
from harness_core.kernel.provider.transport import httpx_transport

from .support import err, ok, scripted_client

ENV = {"LLM_API_KEY": "key-VALUE-1", "LLM_BASE_URL": "https://llm.test/v1", "LLM_MODEL": "model-x"}
MSG = [{"role": "user", "content": "hi"}]


def _via(http, token=lambda: ENV["LLM_API_KEY"]):
    return httpx_transport(http, chat_url(ENV["LLM_BASE_URL"]), token)


@pytest.mark.parametrize("missing", ["LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL"])
@pytest.mark.parametrize("blank", [False, True])
def test_config_error_names_variable_never_value(missing, blank):
    env = {k: v for k, v in ENV.items() if k != missing}
    if blank:
        env[missing] = "   "
    for build in (ChatClient.from_env, OpenAICompatProvider.from_env):
        with pytest.raises(ConfigError) as e:
            build(env=env)
        text = str(e.value)
        assert missing in text
        assert not any(v in text for v in ENV.values())


def test_config_error_lists_every_missing_name():
    with pytest.raises(ConfigError) as e:
        load_settings({})
    assert all(name in str(e.value) for name in ENV)


def test_no_default_in_code_and_settings_repr_hides_key():
    assert "key-VALUE-1" not in repr(load_settings(ENV))


def test_url_is_base_plus_chat_completions():
    assert chat_url("https://llm.test/v1") == "https://llm.test/v1/chat/completions"
    assert chat_url("https://llm.test/v1///") == "https://llm.test/v1/chat/completions"
    assert chat_url("http://h:8000") == "http://h:8000/chat/completions"


def test_request_goes_to_documented_url_with_env_key_and_model():
    http, seen = scripted_client([ok("hi")])
    client = ChatClient.from_env(env=ENV, transport=_via(http))
    client.complete(MSG)
    assert str(seen[0].url) == "https://llm.test/v1/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer key-VALUE-1"
    assert json.loads(seen[0].content)["model"] == "model-x"


def test_token_source_seam_is_used_and_key_not_required():
    http, seen = scripted_client([ok("a"), ok("b")])
    env = {k: v for k, v in ENV.items() if k != "LLM_API_KEY"}
    tokens = iter(["t1", "t2"])
    token = lambda: next(tokens)
    client = ChatClient.from_env(token_source=token, env=env, transport=_via(http, token))
    client.complete(MSG)
    client.complete(MSG)
    assert [r.headers["authorization"] for r in seen] == ["Bearer t1", "Bearer t2"]


def test_provider_token_source_seam_is_used():
    http, seen = scripted_client([ok("a")])
    provider = OpenAICompatProvider("https://x.test/v1", lambda: "plug", "m", client=http)
    provider.complete(MSG, [])
    assert seen[0].headers["authorization"] == "Bearer plug"


def test_explicit_base_url_needs_no_environment():
    http, seen = scripted_client([ok("a")])
    ChatClient("http://explicit:9/v1/", lambda: "t", "m", client=http).complete(MSG)
    assert str(seen[0].url) == "http://explicit:9/v1/chat/completions"


def test_completion_fields_and_min_tokens():
    http, seen = scripted_client([ok("hello", usage={"prompt_tokens": 7, "completion_tokens": 4})])
    client = ChatClient("http://h/v1", lambda: "t", "m", client=http)
    c = client.complete(MSG, max_tokens=5, temperature=0)
    body = json.loads(seen[0].content)
    assert body["max_tokens"] == 2048 and body["temperature"] == 0
    assert (c.message["content"], c.finish_reason, c.tokens_in, c.tokens_out) == (
        "hello",
        "stop",
        7,
        4,
    )
    with pytest.raises(AttributeError):
        c.tokens_in = 1  # frozen


def test_chat_client_failure_is_classified_without_body():
    http, _ = scripted_client([err(429, message="BODY-ECHO")])
    client = ChatClient("http://h/v1", lambda: "t", "m", client=http)
    with pytest.raises(ProviderError) as e:
        client.complete(MSG)
    assert e.value.kind == "rate_limit" and "BODY-ECHO" not in str(e.value)
