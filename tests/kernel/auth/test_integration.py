"""The sources plug into the kernel's `token_source` seam against real local servers."""

import pytest

from harness_core.kernel.auth import ClientCredentialsTokenSource, TokenExchangeSource
from harness_core.kernel.provider import ChatClient, OpenAICompatProvider, ProviderError

from .gateway import Gateway, rpc_reply
from .support import CLIENT_ID, CLIENT_SECRET


@pytest.fixture
def chat():
    servers = []

    def build(expected, reply=None):
        srv = (Gateway(expected, reply) if reply else Gateway(expected)).start()
        servers.append(srv)
        return srv

    yield build
    for srv in servers:
        srv.stop()


def test_chat_client_sends_the_acquired_bearer_token(server, clock, chat):
    gateway = chat(["at-1"])
    source = ClientCredentialsTokenSource(server.token_url, CLIENT_ID, CLIENT_SECRET, clock=clock)
    client = ChatClient(gateway.base + "/v1", source, "m")
    assert client.complete([{"role": "user", "content": "hi"}]).message["content"] == "hi"
    client.complete([{"role": "user", "content": "again"}])
    assert gateway.seen == ["Bearer at-1", "Bearer at-1"]
    assert len(server.token_requests()) == 1


def test_token_is_refreshed_mid_session(server, clock, chat):
    server.expires_in = 100
    gateway = chat(["at-1", "at-2"])
    source = ClientCredentialsTokenSource(server.token_url, CLIENT_ID, CLIENT_SECRET, clock=clock)
    client = ChatClient(gateway.base + "/v1", source, "m")
    client.complete([{"role": "user", "content": "a"}])
    clock.now += 80
    client.complete([{"role": "user", "content": "b"}])
    assert gateway.seen == ["Bearer at-1", "Bearer at-2"]


def test_exchange_source_through_the_provider(server, clock, chat):
    gateway = chat(["at-1-for-user-jwt"])
    source = TokenExchangeSource(
        server.token_url,
        CLIENT_ID,
        CLIENT_SECRET,
        lambda: "user-jwt",
        audience="gateway",
        clock=clock,
    )
    provider = OpenAICompatProvider(gateway.base + "/v1", source, "m")
    assert provider.complete([{"role": "user", "content": "hi"}], []) is not None
    assert gateway.seen == ["Bearer at-1-for-user-jwt"]


def test_gateway_rejects_a_token_it_does_not_expect(server, clock, chat):
    gateway = chat(["something-else"])
    source = ClientCredentialsTokenSource(server.token_url, CLIENT_ID, CLIENT_SECRET, clock=clock)
    with pytest.raises(ProviderError) as exc:
        ChatClient(gateway.base + "/v1", source, "m").complete([{"role": "user", "content": "x"}])
    assert exc.value.kind == "auth"


def test_mcp_http_transport_uses_the_token_source(server, clock, chat):
    http_transport = pytest.importorskip("harness_core.kernel.mcp.http_transport")
    gateway = chat(["at-1"], rpc_reply)
    source = ClientCredentialsTokenSource(server.token_url, CLIENT_ID, CLIENT_SECRET, clock=clock)
    transport = http_transport.HttpTransport(gateway.base + "/mcp", source)
    transport.request("ping")
    transport.request("ping")
    assert gateway.seen == ["Bearer at-1", "Bearer at-1"]
    assert len(server.token_requests()) == 1
