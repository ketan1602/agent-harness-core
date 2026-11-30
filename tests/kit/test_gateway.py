from __future__ import annotations

import json

import httpx
import openai
import pytest

from harness_core.gateway import GatewayServer
from harness_core.testing.gateway_upstream import GatewayUpstream

KEY = "sk-upstream-secret-123"
MSG = [{"role": "user", "content": [{"type": "text", "text": "Request: hi\n\nContext:\n{}"}]}]
TOOLS = [{"type": "function", "function": {"name": "t", "parameters": {"type": "object"}}}]


@pytest.fixture
def up(fake_endpoint):  # fake_endpoint only switches off the autouse client patch
    server = GatewayUpstream()
    yield server
    server.close()


def post(gw, body, token=None, **kw):
    headers = {"Authorization": f"Bearer {token or gw.token}", "User-Agent": "curl/8"}
    return httpx.post(f"{gw.base_url}/chat/completions", json=body, headers=headers, **kw)


def test_non_stream_forward_and_identity(up):
    with GatewayServer(up.base_url, KEY) as gw:
        r = post(gw, {"model": "m", "messages": MSG, "tools": TOOLS, "x_unknown": {"a": 1}})
        assert r.status_code == 200 and r.json()["usage"]["total_tokens"] == 100
        assert gw.recorder.summary()["calls"] == 1
        call = gw.recorder.calls_in_scope("default")[0]
    seen = up.seen[0]
    assert seen["headers"]["User-Agent"].startswith("AsyncOpenAI/Python")
    assert seen["body"]["x_unknown"] == {"a": 1} and seen["body"]["tools"] == TOOLS
    assert seen["body"]["messages"] == MSG
    assert call["model"] == "m" and call["total_tokens"] == 100 and call["error"] is None
    assert KEY not in json.dumps(call) and KEY not in r.text and KEY not in str(r.headers)


def test_stream_drops_unrequested_usage(up):
    with GatewayServer(up.base_url, KEY) as gw:
        r = post(gw, {"model": "m", "messages": MSG, "stream": True})
        text = r.text
        assert text.rstrip().endswith("data: [DONE]")
        chunks = [json.loads(x[6:]) for x in text.split("\n\n") if x.startswith("data: {")]
        assert chunks and all(c["choices"] for c in chunks)
        assert gw.recorder.calls_in_scope("default")[0]["total_tokens"] == 100
        kept = post(gw, {"model": "m", "messages": MSG, "stream": True,
                         "stream_options": {"include_usage": True}}).text
        assert '"usage"' in kept and '"choices": []' in kept


def test_wrong_token_is_local_401(up):
    with GatewayServer(up.base_url, KEY) as gw:
        r = post(gw, {"model": "m", "messages": MSG}, token="nope")
        assert r.status_code == 401 and r.json()["error"]["code"] == "harness.local_auth"
        assert not up.seen
        assert httpx.get(f"{gw.base_url}/nothing").status_code == 404


def test_upstream_401_passed_through(up):
    bad = httpx.post(f"{up.base_url}/chat/completions", json={}, headers={"User-Agent": "curl/8"})
    assert bad.status_code == 401  # the helper reproduces the allowlist rule
    with GatewayServer(up.base_url, KEY) as gw:
        gw.upstream._client = openai.AsyncOpenAI(base_url=up.base_url, api_key=KEY, max_retries=0,
                                                 default_headers={"User-Agent": "Agents/Python 1"})
        r = post(gw, {"model": "m", "messages": MSG})
        assert r.status_code == 401 and r.json()["error"]["code"] == "upstream_401"
        assert gw.recorder.calls_in_scope("default")[0]["error"] == "upstream_401"


def test_upstream_down_is_502(fake_endpoint):
    with GatewayServer("http://127.0.0.1:1/v1", KEY) as gw:
        r = post(gw, {"model": "m", "messages": MSG})
        assert r.status_code == 502 and r.json()["error"]["code"] == "harness.upstream_unreachable"
        assert KEY not in r.text and "127.0.0.1:1" not in r.text


def test_call_cap_429_without_upstream_call(up):
    with GatewayServer(up.base_url, KEY, max_calls_per_scope=2) as gw:
        gw.recorder.begin("s1")
        codes = [post(gw, {"model": "m", "messages": MSG}).status_code for _ in range(3)]
        assert codes == [200, 200, 429] and len(up.seen) == 2
        assert post(gw, {"model": "m", "messages": MSG}).json()["error"]["code"] == "harness.call_cap_exceeded"
        gw.recorder.begin("s2")
        assert post(gw, {"model": "m", "messages": MSG}).status_code == 200
