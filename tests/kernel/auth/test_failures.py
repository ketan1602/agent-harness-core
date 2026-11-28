import socket

import httpx
import pytest

from harness_core.kernel.auth import ClientCredentialsTokenSource, TokenError

from .support import CLIENT_ID, CLIENT_SECRET


def make(server, clock, **kw):
    return ClientCredentialsTokenSource(
        server.token_url, CLIENT_ID, CLIENT_SECRET, clock=clock, **kw
    )


@pytest.mark.parametrize(
    "status,kind,retryable",
    [
        (400, "rejected", False),
        (401, "rejected", False),
        (403, "rejected", False),
        (302, "rejected", False),
        (500, "server_error", True),
        (503, "server_error", True),
    ],
)
def test_non_200_fails_closed(server, clock, status, kind, retryable):
    server.forced = (status, {"error": "x"})
    with pytest.raises(TokenError) as exc:
        make(server, clock)()
    assert (exc.value.kind, exc.value.status, exc.value.retryable) == (kind, status, retryable)


def test_wrong_secret_is_401_from_the_real_endpoint(server, clock):
    src = ClientCredentialsTokenSource(server.token_url, CLIENT_ID, "wrong", clock=clock)
    with pytest.raises(TokenError) as exc:
        src()
    assert exc.value.status == 401


@pytest.mark.parametrize("body", [b"<html>nope</html>", b"", b"{bad json", b"[1, 2]", b'"str"'])
def test_malformed_or_non_object_json(server, clock, body):
    server.forced = (200, body)
    with pytest.raises(TokenError) as exc:
        make(server, clock)()
    assert exc.value.kind == "invalid_response"


@pytest.mark.parametrize(
    "field,kind",
    [
        ("access_token", "missing_token"),
        ("token_type", "bad_token_type"),
        ("expires_in", "bad_expiry"),
    ],
)
def test_missing_fields(server, clock, field, kind):
    server.omit = (field,)
    with pytest.raises(TokenError) as exc:
        make(server, clock)()
    assert exc.value.kind == kind


@pytest.mark.parametrize("token_type", ["mac", "DPoP", "N_A", ""])
def test_non_bearer_token_type(server, clock, token_type):
    server.token_type = token_type
    with pytest.raises(TokenError) as exc:
        make(server, clock)()
    assert exc.value.kind == "bad_token_type"


def test_bearer_token_type_is_case_insensitive(server, clock):
    server.token_type = "bearer"
    assert make(server, clock)() == "at-1"


@pytest.mark.parametrize(
    "body",
    [
        {"access_token": "", "token_type": "Bearer", "expires_in": 5},
        {"access_token": 5, "token_type": "Bearer", "expires_in": 5},
        {"access_token": None, "token_type": "Bearer", "expires_in": 5},
    ],
)
def test_unusable_access_token(server, clock, body):
    server.forced = (200, body)
    with pytest.raises(TokenError) as exc:
        make(server, clock)()
    assert exc.value.kind == "missing_token"


@pytest.mark.parametrize("lifetime", [0, -5, "300", True, None])
def test_unusable_expiry(server, clock, lifetime):
    body = {"access_token": "t", "token_type": "Bearer", "expires_in": lifetime}
    server.forced = (200, body)
    with pytest.raises(TokenError) as exc:
        make(server, clock)()
    assert exc.value.kind == "bad_expiry"


def test_timeout(server, clock):
    server.delay = 1.5
    with pytest.raises(TokenError) as exc:
        make(server, clock, timeout=0.2)()
    assert exc.value.kind == "timeout" and exc.value.retryable


def test_connection_refused(clock):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    src = ClientCredentialsTokenSource(
        f"http://127.0.0.1:{port}/token", CLIENT_ID, CLIENT_SECRET, clock=clock
    )
    with pytest.raises(TokenError) as exc:
        src()
    assert exc.value.kind == "unreachable" and exc.value.__cause__ is None


def test_failure_is_not_cached_and_recovers(server, clock):
    src = make(server, clock)
    server.forced = (500, {})
    with pytest.raises(TokenError):
        src()
    server.forced = None
    assert src() == "at-1"
    assert len(server.token_requests()) == 2


def test_redirects_are_not_followed(server, clock):
    server.forced = (307, {})
    http = httpx.Client(follow_redirects=False)
    with pytest.raises(TokenError) as exc:
        make(server, clock, http=http)()
    assert exc.value.status == 307
