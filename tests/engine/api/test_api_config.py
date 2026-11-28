"""Startup refusal: no JWT settings means no app, unless auth is explicitly disabled."""

import pytest
from structlog.testing import capture_logs

from harness_core.engine.api import AuthConfig, create_app, create_app_from_env, make_authenticator
from harness_core.engine.api.auth_config import AUDIENCE_ENV, ISSUER_ENV, JWKS_URL_ENV

ENV = {
    ISSUER_ENV: "https://i.example.test",
    AUDIENCE_ENV: "aud",
    JWKS_URL_ENV: "http://127.0.0.1/k",
}
ALL = (ISSUER_ENV, AUDIENCE_ENV, JWKS_URL_ENV, "HARNESS_ENGINE_DATABASE_URL")


def test_variable_names():
    assert (ISSUER_ENV, AUDIENCE_ENV, JWKS_URL_ENV) == (
        "HARNESS_ENGINE_JWT_ISSUER",
        "HARNESS_ENGINE_JWT_AUDIENCE",
        "HARNESS_ENGINE_JWKS_URL",
    )


@pytest.mark.parametrize("missing", [ISSUER_ENV, AUDIENCE_ENV, JWKS_URL_ENV])
def test_from_env_names_each_missing_variable_and_never_a_value(missing):
    env = {k: v for k, v in ENV.items() if k != missing}
    with pytest.raises(RuntimeError, match=missing) as err:
        AuthConfig.from_env(env)
    assert "example.test" not in str(err.value) and "127.0.0.1" not in str(err.value)


def test_from_env_with_nothing_names_all_three():
    with pytest.raises(RuntimeError) as err:
        AuthConfig.from_env({})
    assert all(name in str(err.value) for name in (ISSUER_ENV, AUDIENCE_ENV, JWKS_URL_ENV))


def test_from_env_reads_all_three_and_constructor_arguments_work():
    config = AuthConfig.from_env(ENV)
    assert (config.issuer, config.audience, config.jwks_url) == tuple(ENV.values())
    assert AuthConfig("i", "a", "http://127.0.0.1/k") == AuthConfig("i", "a", "http://127.0.0.1/k")


def test_a_default_free_config_is_refused_at_construction():
    with pytest.raises(RuntimeError, match=ISSUER_ENV):
        AuthConfig()
    with pytest.raises(RuntimeError, match=AUDIENCE_ENV):
        AuthConfig(issuer="i")


def test_authenticator_without_a_key_source_is_refused_naming_the_variable():
    with pytest.raises(RuntimeError, match=JWKS_URL_ENV):
        make_authenticator(AuthConfig("i", "a"))


def test_disabling_auth_is_a_constructor_argument_and_warns_loudly():
    with capture_logs() as logs:
        make_authenticator(AuthConfig(disabled=True))
    assert [(e["event"], e["log_level"]) for e in logs] == [("auth_disabled", "warning")]


def test_there_is_no_environment_switch_that_disables_auth(monkeypatch):
    for name in ALL:
        monkeypatch.delenv(name, raising=False)
    for value in ("disabled", "disabled-for-tests", "off", "false", "1"):
        monkeypatch.setenv("HARNESS_ENGINE_AUTH", value)
        with pytest.raises(RuntimeError, match=ISSUER_ENV):
            create_app_from_env()


def test_create_app_from_env_refuses_to_start_without_settings(monkeypatch):
    for name in ALL:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match=JWKS_URL_ENV):
        create_app_from_env()


def test_create_app_requires_an_authenticator():
    with pytest.raises(TypeError):
        create_app(None, None, lambda: None)


def test_disabled_start_still_needs_the_database_url(monkeypatch):
    for name in ALL:
        monkeypatch.delenv(name, raising=False)
    with capture_logs() as logs, pytest.raises(RuntimeError, match="HARNESS_ENGINE_DATABASE_URL"):
        create_app_from_env(auth_disabled=True)
    assert any(e["event"] == "auth_disabled" and e["log_level"] == "warning" for e in logs)


def test_from_env_app_builds_without_connecting_and_reports_not_ready(monkeypatch):
    """Full wiring with a malformed (never dialled) connection string: ready is false."""
    from fastapi.testclient import TestClient

    for name, value in {
        **ENV,
        "HARNESS_ENGINE_DATABASE_URL": "not a conninfo",
        "HARNESS_ENGINE_LEASE_TTL_S": "30",
    }.items():
        monkeypatch.setenv(name, value)
    client = TestClient(create_app_from_env())
    assert client.get("/health").json() == {"live": True, "ready": False}
    assert client.get("/health/ready").status_code == 503
    assert client.get("/api/v1/runs").status_code == 401
