"""Authentication with an injected key resolver (no network): refusal, caller, correlation."""

import time

import jwt
import pytest
from fastapi.testclient import TestClient

from harness_core.engine.api import AuthConfig, PromMetrics, create_app, make_authenticator
from harness_core.engine.engine import Engine
from harness_core.engine.testkit import FakeClock, InMemoryStore
from harness_core.engine.triggers import build_trigger
from tests.engine.api.fixtures import BODY, TRIGGER
from tests.engine.api.keys import AUD, ISS, KEY, OTHER, bearer


class LocalKeys:
    def signing_key(self, token):
        return KEY.public_key()


@pytest.fixture
def secured():
    engine = Engine(InMemoryStore(), FakeClock(), 30)
    auth = make_authenticator(AuthConfig(ISS, AUD), LocalKeys())
    trigger = {"alert": build_trigger(TRIGGER)}
    app = create_app(engine, PromMetrics(), lambda: None, trigger, authenticator=auth)
    return TestClient(app), engine


def test_no_token_is_401_and_creates_nothing(secured):
    client, engine = secured
    r = client.post("/api/v1/runs", json=BODY)
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
    assert engine.list_runs() == []
    # authentication runs before body checks
    assert client.post("/api/v1/runs", json={**BODY, "prompt": "x"}).status_code == 401


@pytest.mark.parametrize(
    "hdr",
    [
        {"Authorization": "Basic abc"},
        {"Authorization": "Bearer garbage"},
        bearer(exp=time.time() - 10),
        bearer(aud="someone-else"),
        bearer(iss="https://evil.example.test"),
        bearer(sub=None),
        bearer(key=OTHER),
    ],
    ids=[
        "basic",
        "garbage",
        "expired",
        "wrong-audience",
        "wrong-issuer",
        "no-subject",
        "wrong-key",
    ],
)
def test_bad_tokens_are_401(secured, hdr):
    client, engine = secured
    assert client.post("/api/v1/runs", json=BODY, headers=hdr).status_code == 401
    assert client.get("/api/v1/runs", headers=hdr).status_code == 401
    assert (
        client.post("/api/v1/triggers/alert", json={"event_id": "e"}, headers=hdr).status_code
        == 401
    )
    assert engine.list_runs() == []


def test_hs256_token_is_rejected(secured):
    client, _ = secured
    claims = {"iss": ISS, "aud": AUD, "sub": "x", "exp": time.time() + 60}
    bad = jwt.encode(claims, "k" * 40, algorithm="HS256")
    assert client.get("/api/v1/runs", headers={"Authorization": f"Bearer {bad}"}).status_code == 401


def test_health_and_metrics_stay_open(secured):
    client, _ = secured
    assert client.get("/health").status_code == 200 and client.get("/metrics").status_code == 200


def test_caller_is_the_authenticated_subject_and_cannot_be_forged(secured):
    client, engine = secured
    run = client.post("/api/v1/runs", json=BODY, headers=bearer()).json()
    assert run["caller"] == "svc-orchestrator"
    assert engine.get_run(run["run_id"]).caller == "svc-orchestrator"
    forged = {**BODY, "caller": "root"}
    assert client.post("/api/v1/runs", json=forged, headers=bearer()).status_code == 422


def test_trigger_run_records_the_authenticated_caller(secured):
    client, _ = secured
    r = client.post("/api/v1/triggers/alert", json={"event_id": "e1"}, headers=bearer(sub="alerts"))
    assert r.json()[0]["caller"] == "alerts"


def test_correlation_id_header_body_and_generated(secured):
    client, _ = secured
    r = client.post("/api/v1/runs", json=BODY, headers={**bearer(), "X-Correlation-ID": "corr-1"})
    assert r.headers["x-correlation-id"] == "corr-1" and r.json()["correlation_id"] == "corr-1"
    both = {**bearer(), "X-Correlation-ID": "corr-1"}
    r = client.post("/api/v1/runs", json={**BODY, "correlation_id": "corr-2"}, headers=both)
    assert r.json()["correlation_id"] == "corr-2"  # body wins
    r = client.post("/api/v1/runs", json=BODY, headers=bearer())
    assert (
        r.json()["correlation_id"] and r.headers["x-correlation-id"] == r.json()["correlation_id"]
    )
    bad = {**bearer(), "X-Correlation-ID": "bad id!"}
    assert client.post("/api/v1/runs", json=BODY, headers=bad).status_code == 422
    assert (
        client.post(
            "/api/v1/runs", json={**BODY, "correlation_id": "bad id!"}, headers=bearer()
        ).status_code
        == 422
    )


def _finish(engine, run_id, state, reason="", with_step=True):
    lease = engine.claim("w")
    assert lease.run_id == run_id
    if with_step:
        seq = engine.begin_step(run_id, lease.epoch, "act", f"{run_id}:act", True).seq
        engine.complete_step(run_id, lease.epoch, seq, "blob://r", "hash-abc")
    engine.finish(run_id, lease.epoch, state, reason)


def test_invocation_succeeded_verified_carries_evidence_and_correlation(secured):
    client, engine = secured
    body = {**BODY, "correlation_id": "corr-9"}
    rid = client.post("/api/v1/runs", json=body, headers=bearer()).json()["run_id"]
    assert client.get(f"/api/v1/runs/{rid}/invocation", headers=bearer()).status_code == 409
    _finish(engine, rid, "succeeded")
    out = client.get(f"/api/v1/runs/{rid}/invocation", headers=bearer()).json()
    got = (out["status"], out["evidence"], out["correlation_id"], out["caller"])
    assert got == ("succeeded_verified", ["hash-abc"], "corr-9", "svc-orchestrator")


def test_succeeded_verified_without_evidence_is_rejected_at_the_boundary(secured):
    client, engine = secured
    rid = client.post("/api/v1/runs", json=BODY, headers=bearer()).json()["run_id"]
    _finish(engine, rid, "succeeded", with_step=False)
    r = client.get(f"/api/v1/runs/{rid}/invocation", headers=bearer())
    assert r.status_code == 502 and "evidence" in r.json()["detail"]


def test_invocation_needs_human(secured):
    client, engine = secured
    rid = client.post("/api/v1/runs", json=BODY, headers=bearer()).json()["run_id"]
    _finish(engine, rid, "failed", "needs_human", with_step=False)
    r = client.get(f"/api/v1/runs/{rid}/invocation", headers=bearer())
    assert r.json()["status"] == "failed_needs_human"
