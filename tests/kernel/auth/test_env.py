import pytest

from harness_core.kernel.auth import (
    AUDIENCE_ENV,
    ID_ENV,
    ISSUER_ENV,
    SCOPE_ENV,
    SECRET_ENV,
    URL_ENV,
    ClientCredentialsTokenSource,
    sources_from_env,
)
from harness_core.kernel.provider import ConfigError

from .support import CLIENT_ID, CLIENT_SECRET


def env_for(server, **extra):
    return {URL_ENV: server.token_url, ID_ENV: CLIENT_ID, SECRET_ENV: CLIENT_SECRET, **extra}


def test_builds_from_token_url_with_audience_and_scope(server, clock):
    env = env_for(server, **{AUDIENCE_ENV: "gw", SCOPE_ENV: "a b"})
    src = sources_from_env(env, clock=clock)
    assert isinstance(src, ClientCredentialsTokenSource) and src() == "at-1"
    form = server.token_requests()[0].form
    assert form["audience"] == "gw" and form["scope"] == "a b"


def test_builds_from_issuer_via_discovery(server, clock):
    env = {ISSUER_ENV: server.base, ID_ENV: CLIENT_ID, SECRET_ENV: CLIENT_SECRET}
    assert sources_from_env(env, clock=clock)() == "at-1"


def test_explicit_token_url_wins_over_issuer(server, clock):
    env = env_for(server, **{ISSUER_ENV: "https://unused.example.com"})
    assert sources_from_env(env, clock=clock)() == "at-1"
    assert all(r.path == "/oauth/token" for r in server.requests)


def test_reads_os_environ_when_env_is_none(server, monkeypatch):
    for name, value in env_for(server).items():
        monkeypatch.setenv(name, value)
    assert isinstance(sources_from_env(), ClientCredentialsTokenSource)


@pytest.mark.parametrize(
    "missing,named",
    [
        (ID_ENV, ID_ENV),
        (SECRET_ENV, SECRET_ENV),
        (URL_ENV, URL_ENV),
    ],
)
def test_missing_values_name_only_the_variable(server, missing, named):
    env = env_for(server)
    del env[missing]
    with pytest.raises(ConfigError, match=named) as exc:
        sources_from_env(env)
    assert CLIENT_SECRET not in str(exc.value) and server.base not in str(exc.value)


def test_missing_everything_names_every_variable():
    with pytest.raises(ConfigError) as exc:
        sources_from_env({})
    assert URL_ENV in str(exc.value) and ISSUER_ENV in str(exc.value)


def test_blank_values_count_as_missing(server):
    with pytest.raises(ConfigError, match=SECRET_ENV):
        sources_from_env(env_for(server, **{SECRET_ENV: "   "}))


@pytest.mark.parametrize("name", [URL_ENV, ISSUER_ENV])
def test_plain_http_non_loopback_refused_naming_variable(name):
    env = {name: "http://auth.example.com/x", ID_ENV: "c", SECRET_ENV: CLIENT_SECRET}
    with pytest.raises(ConfigError, match=name) as exc:
        sources_from_env(env)
    assert "auth.example.com" not in str(exc.value) and CLIENT_SECRET not in str(exc.value)


def test_https_non_loopback_is_accepted():
    env = {URL_ENV: "https://auth.example.com/token", ID_ENV: "c", SECRET_ENV: "s"}
    assert isinstance(sources_from_env(env), ClientCredentialsTokenSource)
