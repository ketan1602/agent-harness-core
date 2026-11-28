import threading

import pytest

from harness_core.kernel.auth import ClientCredentialsTokenSource
from harness_core.kernel.provider import ConfigError

from .support import CLIENT_ID, CLIENT_SECRET


def make(server, clock, **kw):
    return ClientCredentialsTokenSource(
        server.token_url, CLIENT_ID, CLIENT_SECRET, clock=clock, **kw
    )


def test_basic_auth_is_default_and_form_is_exact(server, clock):
    src = make(server, clock, audience="gateway", scope="read write")
    assert src() == "at-1"
    (req,) = server.token_requests()
    assert req.method == "POST" and req.headers["Authorization"].startswith("Basic ")
    assert req.client_credentials() == (CLIENT_ID, CLIENT_SECRET)
    assert req.form == {
        "grant_type": "client_credentials",
        "audience": "gateway",
        "scope": "read write",
    }
    assert req.headers["Content-Type"] == "application/x-www-form-urlencoded"


def test_post_auth_puts_credentials_in_the_body_only(server, clock):
    src = make(server, clock, auth_method="client_secret_post")
    assert src() == "at-1"
    (req,) = server.token_requests()
    assert "Authorization" not in req.headers
    assert req.form == {
        "grant_type": "client_credentials",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
    }


def test_optional_fields_are_omitted(server, clock):
    make(server, clock)()
    assert set(server.token_requests()[0].form) == {"grant_type"}


def test_basic_header_form_encodes_special_characters(server, clock):
    src = ClientCredentialsTokenSource(server.token_url, "a b", "p:w+d", clock=clock)
    with pytest.raises(Exception, match="rejected"):
        src()
    assert server.token_requests()[0].client_credentials() == ("a b", "p:w+d")


def test_caches_until_expiry_minus_skew(server, clock):
    server.expires_in = 100
    src = make(server, clock)
    assert src() == "at-1"
    clock.now += 69
    assert src() == "at-1" and len(server.token_requests()) == 1
    clock.now += 1  # exactly 30 s before expiry: refresh
    assert src() == "at-2" and len(server.token_requests()) == 2


def test_custom_skew_and_refresh_after_expiry(server, clock):
    server.expires_in = 100
    src = make(server, clock, skew=0)
    assert src() == "at-1"
    clock.now += 99.9
    assert src() == "at-1"
    clock.now += 0.2
    assert src() == "at-2"
    clock.now += 500
    assert src() == "at-3"


def test_burst_of_50_threads_causes_exactly_one_request(server, clock):
    server.delay = 0.3
    src, barrier, out = make(server, clock), threading.Barrier(50), []

    def worker():
        barrier.wait()
        out.append(src())

    threads = [threading.Thread(target=worker) for _ in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert out == ["at-1"] * 50 and len(server.token_requests()) == 1


def test_burst_after_expiry_refreshes_once(server, clock):
    server.expires_in = 100
    src = make(server, clock)
    src()
    clock.now += 1000
    server.delay, barrier, out = 0.3, threading.Barrier(50), []

    def worker():
        barrier.wait()
        out.append(src())

    threads = [threading.Thread(target=worker) for _ in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert out == ["at-2"] * 50 and len(server.token_requests()) == 2


@pytest.mark.parametrize("kw", [{"auth_method": "mtls"}, {"skew": -1}])
def test_bad_construction_is_loud(server, kw):
    with pytest.raises((ConfigError, ValueError)):
        ClientCredentialsTokenSource(server.token_url, CLIENT_ID, CLIENT_SECRET, **kw)


@pytest.mark.parametrize("cid,secret", [("", "s"), ("c", ""), ("", "")])
def test_empty_credentials_refused(server, cid, secret):
    with pytest.raises(ConfigError):
        ClientCredentialsTokenSource(server.token_url, cid, secret)
