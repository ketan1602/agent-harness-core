"""The client secret, subject token and access tokens must appear nowhere: not in logs, exception
text (str, repr, formatted traceback), source reprs, or the URLs the server received."""

import traceback

import structlog

from harness_core.kernel.auth import (
    ClientCredentialsTokenSource,
    TokenError,
    TokenExchangeSource,
    oidc_discovery,
    sources_from_env,
)
from harness_core.kernel.auth.clientauth import ClientAuth

from .support import CLIENT_ID, CLIENT_SECRET

SUBJECT = "subject-TOKEN-Qx7"
LEAKY = {"error": "x", "echo": CLIENT_SECRET, "access_token": "FAILTOK-77", "subject": SUBJECT}


def failures(server, clock, make):
    """Run every failure mode with bodies that echo the secrets; return captured errors."""
    errors = []
    scenarios = [
        {"forced": (400, LEAKY)},
        {"forced": (401, LEAKY)},
        {"forced": (500, LEAKY)},
        {"forced": (200, b"not json " + CLIENT_SECRET.encode())},
        {
            "forced": (
                200,
                {
                    "note": "FAILTOK-77",
                    "echo": CLIENT_SECRET,
                    "token_type": "Bearer",
                    "expires_in": 5,
                },
            )
        },
        {"forced": (200, {"access_token": "FAILTOK-77", "token_type": "mac", "expires_in": 5})},
        {"forced": (200, {"access_token": "FAILTOK-77", "token_type": "Bearer"})},
        {"delay": 1.0},
        {"forced": None, "delay": 0},
    ]
    for scenario in scenarios:
        for name, value in scenario.items():
            setattr(server, name, value)
        try:
            make(timeout=0.2)()
        except TokenError as exc:
            errors.append(exc)
    server.forced, server.delay = None, 0
    return errors


def assert_clean(texts, secrets):
    blob = "\n".join(texts)
    for secret in secrets:
        assert secret not in blob, f"leaked {secret[:6]}..."


def exception_texts(exc):
    return [str(exc), repr(exc), "".join(traceback.format_exception(exc)), repr(exc.args)]


def test_client_credentials_never_leak(server, clock):
    def make(**kw):
        return ClientCredentialsTokenSource(
            server.token_url, CLIENT_ID, CLIENT_SECRET, clock=clock, **kw
        )

    with structlog.testing.capture_logs() as logs:
        errors = failures(server, clock, make)
        good = make()
        token = good()
    assert len(errors) >= 8 and token.startswith("at-")
    texts = [repr(logs), repr(good), str(good), repr(vars(good)["_auth"])]
    for exc in errors:
        texts += exception_texts(exc)
    assert_clean(texts, [CLIENT_SECRET, SUBJECT, "FAILTOK-77", token])
    assert any(e["event"] == "token_acquired" for e in logs)
    assert "expires_in" in repr(logs)


def test_success_log_carries_no_token(server, clock):
    with structlog.testing.capture_logs() as logs:
        src = ClientCredentialsTokenSource(server.token_url, CLIENT_ID, CLIENT_SECRET, clock=clock)
        token = src()
    assert token not in repr(logs) and CLIENT_SECRET not in repr(logs)


def test_exchange_never_leaks_subject_secret_or_tokens(server, clock):
    def make(**kw):
        return TokenExchangeSource(
            server.token_url,
            CLIENT_ID,
            CLIENT_SECRET,
            lambda: SUBJECT,
            audience="down",
            clock=clock,
            **kw,
        )

    with structlog.testing.capture_logs() as logs:
        errors = failures(server, clock, make)
        good = make()
        token = good()
    texts = [repr(logs), repr(good), str(good)]
    for exc in errors:
        texts += exception_texts(exc)
    assert_clean(texts, [CLIENT_SECRET, SUBJECT, "FAILTOK-77", token])


def test_secret_never_in_url_or_query_string(server, clock):
    for method in ("client_secret_basic", "client_secret_post"):
        ClientCredentialsTokenSource(
            server.token_url, CLIENT_ID, CLIENT_SECRET, clock=clock, auth_method=method
        )()
    TokenExchangeSource(
        server.token_url, CLIENT_ID, CLIENT_SECRET, lambda: SUBJECT, audience="d", clock=clock
    )()
    oidc_discovery(server.base)
    assert server.requests
    for req in server.requests:
        assert "?" not in req.path
        assert CLIENT_SECRET not in req.path and SUBJECT not in req.path


def test_secret_and_subject_only_in_body_or_basic_header(server, clock):
    ClientCredentialsTokenSource(server.token_url, CLIENT_ID, CLIENT_SECRET, clock=clock)()
    req = server.token_requests()[0]
    assert CLIENT_SECRET not in repr(req.form)
    assert CLIENT_SECRET not in req.headers["Authorization"]  # base64, not plaintext


def test_env_source_and_config_errors_never_leak(server, clock):
    env = {
        "HARNESS_OIDC_TOKEN_URL": server.token_url,
        "HARNESS_OIDC_CLIENT_ID": CLIENT_ID,
        "HARNESS_OIDC_CLIENT_SECRET": CLIENT_SECRET,
    }
    src = sources_from_env(env, clock=clock)
    assert CLIENT_SECRET not in repr(src) + str(src)
    bad = {**env, "HARNESS_OIDC_TOKEN_URL": "http://auth.example.com/t"}
    try:
        sources_from_env(bad)
    except ValueError as exc:
        assert_clean(exception_texts(exc), [CLIENT_SECRET])
    else:
        raise AssertionError("plain http must be refused")


def test_client_auth_repr_and_str_hide_secret():
    auth = ClientAuth(CLIENT_ID, CLIENT_SECRET, "client_secret_post")
    assert_clean([repr(auth), str(auth), f"{auth}", f"{auth!r}"], [CLIENT_SECRET])
