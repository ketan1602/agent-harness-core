"""HttpTransport credential handling: redirects, malformed credentials, failing sources."""

import traceback

import httpx
import pytest

from harness_core.kernel.mcp import HttpTransport, McpError
from harness_core.kernel.mcp.errors import CODE_AUTH

from .http_support import URL, as_json, make


def test_redirect_is_not_followed_so_the_credential_cannot_leave():
    seen_hosts = []

    def respond(request, body):
        seen_hosts.append(request.url.host)
        return httpx.Response(302, headers={"location": "https://evil.test/steal"})

    client = httpx.Client(transport=httpx.MockTransport(lambda r: respond(r, None)))
    transport = HttpTransport(URL, token_source=lambda: "tok-abcdef", client=client)
    with pytest.raises(McpError):
        transport.request("initialize")
    assert seen_hosts == ["mcp.test"]


@pytest.mark.parametrize("token", ["", "has space", "line\nbreak", None, 5])
def test_empty_or_malformed_credentials_are_refused_without_echoing_them(token):
    transport, seen = make(lambda r, b: httpx.Response(200), token_source=lambda: token)
    with pytest.raises(McpError) as caught:
        transport.request("initialize")
    assert caught.value.code == CODE_AUTH and seen == []
    assert "break" not in str(caught.value) and "space" not in str(caught.value)


def test_a_failing_token_source_cannot_leak_its_message():
    def source():
        raise RuntimeError("vault said: tok-LEAKED-SECRET-123")

    transport, seen = make(lambda r, b: httpx.Response(200), token_source=source)
    with pytest.raises(McpError) as caught:
        transport.request("initialize")
    text = "".join(traceback.format_exception(caught.value))
    assert "LEAKED" not in text and caught.value.__cause__ is None and seen == []


def test_token_is_read_per_request():
    tokens = iter(["first-token", "second-token"])
    transport, seen = make(lambda r, b: as_json(b, {}), token_source=lambda: next(tokens))
    transport.request("a")
    transport.request("b")
    assert [r.headers["authorization"] for r in seen] == [
        "Bearer first-token",
        "Bearer second-token",
    ]
