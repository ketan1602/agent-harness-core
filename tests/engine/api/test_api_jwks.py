"""The production key path: signing keys fetched from a JWKS URL (a 127.0.0.1 test server)."""

import time

import pytest
from fastapi.testclient import TestClient
from structlog.testing import capture_logs

from harness_core.engine.api import (
    AuthConfig,
    JwksResolver,
    PromMetrics,
    create_app,
    make_authenticator,
)
from harness_core.engine.engine import Engine
from harness_core.engine.testkit import FakeClock, InMemoryStore
from tests.engine.api.fixtures import BODY
from tests.engine.api.keys import AUD, ISS, OTHER, JwksServer, bearer, mint


@pytest.fixture(scope="module")
def jwks():
    server = JwksServer()
    yield server
    server.stop()


@pytest.fixture
def client(jwks):
    config = AuthConfig(ISS, AUD, jwks.url)
    engine = Engine(InMemoryStore(), FakeClock(), 30)
    auth = make_authenticator(config)  # default resolver: JwksResolver(config.jwks_url)
    app = create_app(engine, PromMetrics(), lambda: None, authenticator=auth)
    return TestClient(app), engine


def test_valid_token_is_accepted_with_keys_from_the_jwks_url(client, jwks):
    http, engine = client
    r = http.post("/api/v1/runs", json=BODY, headers=bearer())
    assert r.status_code == 200 and r.json()["caller"] == "svc-orchestrator"
    assert jwks.hits >= 1 and len(engine.list_runs()) == 1


def test_refused_tokens_with_the_real_resolver(client):
    http, engine = client
    refused = [
        {},
        bearer(aud="someone-else"),
        bearer(iss="https://other-issuer.example.test"),
        bearer(exp=time.time() - 5),
        bearer(key=OTHER),  # signed by a key that is not in the set
        bearer(kid="unknown-kid"),  # kid absent from the set
    ]
    for hdr in refused:
        assert http.post("/api/v1/runs", json=BODY, headers=hdr).status_code == 401
    assert engine.list_runs() == []


def test_a_token_is_never_logged(client):
    http, _ = client
    secret = mint(aud="someone-else")
    with capture_logs() as logs:
        http.post("/api/v1/runs", json=BODY, headers={"Authorization": f"Bearer {secret}"})
        http.post("/api/v1/runs", json=BODY, headers={"Authorization": "Bearer not-a-jwt"})
    assert logs and all(e["event"] == "auth_rejected" for e in logs)
    assert secret not in repr(logs) and "not-a-jwt" not in repr(logs)
    assert {e["reason"] for e in logs} <= {"InvalidAudienceError", "DecodeError"}


def test_resolver_is_lazy_about_the_network(jwks):
    before = jwks.hits
    JwksResolver(jwks.url)
    assert jwks.hits == before  # constructing never fetches
