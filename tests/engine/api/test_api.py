"""Run API behaviour with authentication explicitly disabled (see test_api_auth for auth)."""

from harness_core.engine.worker import ActivityRegistry, Worker
from tests.engine.api.fixtures import BODY


def _registry():
    reg = ActivityRegistry()
    reg.register("act")(lambda ctx: "blob://r")
    return reg


def test_start_is_idempotent_and_get_shows_steps(api):
    client, (engine, _), _ = api
    a = client.post("/api/v1/runs", json={**BODY, "dedupe_key": "k1"}).json()
    b = client.post("/api/v1/runs", json={**BODY, "dedupe_key": "k1"}).json()
    assert a["run_id"] == b["run_id"] and a["state"] == "queued"
    Worker(engine, _registry(), "w", 30).run_once()
    got = client.get(f"/api/v1/runs/{a['run_id']}").json()
    assert got["run"]["state"] == "succeeded" and got["steps"][0]["state"] == "completed"
    listed = client.get("/api/v1/runs", params={"owner": "o1"}).json()
    assert [r["run_id"] for r in listed] == [a["run_id"]]
    assert client.get("/api/v1/runs", params={"state": "queued"}).json() == []


def test_budget_and_unknown_run(api):
    client, _, _ = api
    r = client.post("/api/v1/runs", json={**BODY, "budget": {"max_steps": 3}}).json()
    assert r["budget"]["max_steps"] == 3
    assert client.get("/api/v1/runs/nope").status_code == 404
    assert client.post("/api/v1/runs/nope/cancel").status_code == 404


def test_cancel_and_signal(api):
    client, _, _ = api
    rid = client.post("/api/v1/runs", json=BODY).json()["run_id"]
    signal = {"name": "go", "signal_id": "s1"}
    assert client.post(f"/api/v1/runs/{rid}/signal", json=signal).status_code == 200
    out = client.post(f"/api/v1/runs/{rid}/cancel").json()
    assert out["cancel_requested_at"] is not None


def test_content_like_bodies_rejected(api):
    client, (engine, _), _ = api
    for bad in (
        {**BODY, "prompt": "write me"},
        {**BODY, "dedupe_key": "sk-abcdefgh12345"},
        {**BODY, "budget": {"content": "x"}},
    ):
        assert client.post("/api/v1/runs", json=bad).status_code == 422
    assert client.post("/api/v1/runs", json={**BODY, "extra": 1}).status_code == 422
    rid = client.post("/api/v1/runs", json=BODY).json()["run_id"]
    reply = {"name": "n", "signal_id": "s", "reply": "x"}
    assert client.post(f"/api/v1/runs/{rid}/signal", json=reply).status_code == 422
    assert len(engine.list_runs()) == 1


def test_trigger_endpoint(api):
    client, _, _ = api
    r1 = client.post("/api/v1/triggers/alert", json={"event_id": "e1"}).json()
    r2 = client.post("/api/v1/triggers/alert", json={"event_id": "e1"}).json()
    assert r1[0]["run_id"] == r2[0]["run_id"]
    assert client.post("/api/v1/triggers/alert", json={}).status_code == 422
    leaky = {"event_id": "e", "prompt": "x"}
    assert client.post("/api/v1/triggers/alert", json=leaky).status_code == 422
    assert client.post("/api/v1/triggers/none", json={"event_id": "e"}).status_code == 404


def test_health_and_metrics(api):
    client, (engine, prom), state = api
    assert client.get("/health").json() == {"live": True, "ready": True}
    assert client.get("/health/ready").status_code == 200
    state["ok"] = False
    assert client.get("/health").json() == {"live": True, "ready": False}
    assert client.get("/health/ready").status_code == 503
    client.post("/api/v1/runs", json=BODY)
    Worker(engine, _registry(), "w", 30, metrics=prom).run_once()
    text = client.get("/metrics").text
    assert 'run_engine_worker_runs_total{outcome="succeeded"} 1.0' in text
    assert "run_engine_worker_steps_completed_total" in text
