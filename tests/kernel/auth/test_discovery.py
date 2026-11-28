import pytest

from harness_core.kernel.auth import (
    ClientCredentialsTokenSource,
    TokenError,
    clear_discovery_cache,
    oidc_discovery,
    token_url_from_issuer,
)
from harness_core.kernel.provider import ConfigError

from .support import CLIENT_ID, CLIENT_SECRET

WELL_KNOWN = "/.well-known/openid-configuration"


def test_discovery_returns_document_and_caches(server):
    issuer = server.base + "/realms/main"
    doc = oidc_discovery(issuer)
    assert doc["issuer"] == issuer and doc["token_endpoint"] == server.token_url
    assert server.requests[0].path == "/realms/main" + WELL_KNOWN
    doc["token_endpoint"] = "tampered"
    assert oidc_discovery(issuer)["token_endpoint"] == server.token_url
    assert len(server.requests) == 1
    clear_discovery_cache()
    oidc_discovery(issuer)
    assert len(server.requests) == 2


def test_trailing_slash_issuer_must_match_document_exactly(server):
    with pytest.raises(TokenError) as exc:
        oidc_discovery(server.base + "/realms/main/")
    assert exc.value.kind == "issuer_mismatch"


def test_issuer_mismatch_is_loud_and_not_cached(server):
    server.issuer_override = "https://other.example.com"
    with pytest.raises(TokenError) as exc:
        oidc_discovery(server.base)
    assert exc.value.kind == "issuer_mismatch"
    assert "other.example.com" not in str(exc.value)
    server.issuer_override = None
    assert oidc_discovery(server.base)["issuer"] == server.base


def test_token_url_from_issuer_feeds_a_source(server, clock):
    url = token_url_from_issuer(server.base)
    assert url == server.token_url
    src = ClientCredentialsTokenSource(url, CLIENT_ID, CLIENT_SECRET, clock=clock)
    assert src() == "at-1"


def test_discovered_plain_http_non_loopback_endpoint_refused(server):
    server.discovery_token_endpoint = "http://auth.example.com/token"
    with pytest.raises(TokenError) as exc:
        token_url_from_issuer(server.base)
    assert exc.value.kind == "discovery"


@pytest.mark.parametrize("issuer", ["", "   ", "auth.example.com", "http://auth.example.com"])
def test_issuer_is_required_and_secure(issuer):
    with pytest.raises(ConfigError):
        oidc_discovery(issuer)


def test_discovery_http_failure(server):
    server.discovery_forced = (404, {"error": "nope"})
    with pytest.raises(TokenError) as exc:
        oidc_discovery(server.base)
    assert exc.value.kind == "discovery" and exc.value.status == 404
