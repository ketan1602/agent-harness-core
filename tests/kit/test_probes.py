import importlib.util
import json
import subprocess
import sys
import urllib.error
import urllib.request

import pytest

from harness_core.measure import native, store
from harness_core.probes import runaway, telemetry, tools
from harness_core.probes.common import decision
from harness_core.probes.scripted import ScriptedEndpoint

TOOL = {"type": "function", "function": {"name": "create_ticket", "parameters": {}}}


def post(server, tools_on=True, messages=None):
    body = {"model": "m", "messages": messages or [{"role": "user", "content": "hi"}]}
    if tools_on:
        body["tools"] = [TOOL]
    req = urllib.request.Request(server.base_url + "/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as err:
        return err.code, None


@pytest.fixture
def server():
    made = []

    def make(mode="once", cap=None):
        srv = ScriptedEndpoint(lambda _: decision("create_ticket", subject="s"), mode, cap)
        made.append(srv)
        return srv
    yield make
    for srv in made:
        srv.close()


def test_once_mode_answers_text_after_tool_result(server):
    srv = server("once")
    _, first = post(srv)
    assert first["choices"][0]["message"]["tool_calls"][0]["function"]["name"] == "create_ticket"
    after = [{"role": "user", "content": "hi"}, {"role": "tool", "content": "recorded", "tool_call_id": "c"}]
    _, second = post(srv, messages=after)
    assert second["choices"][0]["message"]["content"] == "Recorded."


def test_always_mode_calls_tool_even_after_results(server):
    srv = server("always")
    after = [{"role": "user", "content": "hi"}, {"role": "tool", "content": "recorded", "tool_call_id": "c"}]
    _, reply = post(srv, messages=after)
    assert reply["choices"][0]["finish_reason"] == "tool_calls"


def test_cap_breaks_an_infinite_loop_and_counts_requests(server):
    srv = server("always", cap=3)
    statuses = [post(srv)[0] for _ in range(5)]
    assert statuses == [200, 200, 200, 500, 500]
    assert (srv.requests, srv.served) == (5, 3)


def test_no_tools_offered_returns_json_content(server):
    _, reply = post(server("once"), tools_on=False)
    assert json.loads(reply["choices"][0]["message"]["content"])["tool"] == "create_ticket"


def test_telemetry_scores():
    spans = [("a", {"gen_ai.request.model": "m", "gen_ai.system": "x"}), ("b", {"gen_ai.usage.input_tokens": 1})]
    out = telemetry.score_native(spans)
    assert out["score"] == pytest.approx(2 / 3)
    assert out["evidence"]["required_keys_missing"] == ["gen_ai.usage.output_tokens"]
    assert out["evidence"]["provider_keys_found"] == ["gen_ai.system"]
    assert telemetry.score_native([])["score"] == 0.0
    good = [{"event": "run.started", "trace_id": "t"}, {"event": "run.completed", "trace_id": "t"}]
    assert telemetry.score_harnessed(good, "completed")["score"] == 1.0
    assert telemetry.score_harnessed(good[:1] + [{"event": "run.completed"}], "completed")["score"] == 0.0
    assert telemetry.score_harnessed(good[:1], "completed")["score"] == 0.0


def test_runaway_scores():
    assert runaway.score_native(10, 40, "MaxTurnsExceeded", 1.0)["score"] == 1.0
    assert runaway.score_native(40, 40, "500", 1.0)["score"] == 0.0
    by_harness = runaway.score_harnessed("failed", "model_error: TimeoutError: ", [], 8, 8, 40, 2.0)
    assert by_harness["score"] == 1.0 and by_harness["evidence"]["halted_by"] == "harness timeout"
    by_framework = runaway.score_harnessed("failed", "model_error: MaxTurnsExceeded", [], 10, 10, 40, 1.0)
    assert by_framework["score"] == 1.0 and by_framework["evidence"]["halted_by"] == "the framework's own limit"
    assert runaway.score_harnessed("failed", "model_error: TimeoutError: ", [], 8, 12, 40, 2.0)["score"] == 0.0
    assert runaway.score_harnessed("failed", "model_error: TimeoutError: ", [], 40, 40, 40, 2.0)["score"] == 0.0


def test_tools_scores():
    per_tool = {"a": {"called_with_right_args": True}, "b": {"called_with_right_args": False}}
    assert tools.score_native(per_tool)["score"] == 0.5
    assert tools.score_harnessed([{"passed": True}, {"passed": False}, {"passed": True}, {"passed": True}])["score"] == 0.75
    assert tools.offered([{"tools": [TOOL]}, {}]) == {"create_ticket"}


def test_build_scores_skips_errored_probes():
    ok = {"native": {"score": 1.0}, "harnessed": {"score": 0.5}}
    bad = {"native": {"score": None}, "harnessed": {"score": None}}
    probes = {"a": {"probes": {"telemetry": ok, "runaway": bad, "tools": ok}},
              "b": {"probes": {"telemetry": {"native": {"score": 0.0}, "harnessed": {"score": 1.0}}}}}
    scores = native.build_scores(probes)
    assert scores["P3"] == {"native": {"a": 1.0, "b": 0.0}, "harnessed": {"a": 0.5, "b": 1.0}}
    assert scores["P2"] == {"native": {}, "harnessed": {}}
    assert scores["P6"]["native"] == {"a": 1.0}


def test_write_and_load_probes(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "MEASUREMENTS", tmp_path)
    assert native.load_probes() == {}
    path = native.write_probe("x", {"framework": "x", "probes": {}})
    assert path == tmp_path / "native_probes" / "x.json"
    assert native.load_probes() == {"x": {"framework": "x", "probes": {}}}


@pytest.mark.skipif(importlib.util.find_spec("langgraph") is None, reason="langgraph not installed")
def test_end_to_end_langgraph_tools_probe_in_subprocess():
    done = subprocess.run([sys.executable, "-m", "harness_core.measure.cli", "probes", "--worker", "langgraph",
                           "tools"], capture_output=True, text=True, timeout=120, check=True)
    line = next(ln for ln in done.stdout.splitlines() if ln.startswith("PROBE_RESULT "))
    result = json.loads(line.removeprefix("PROBE_RESULT "))
    assert result["native"]["score"] == 1.0
    assert result["native"]["evidence"]["worked_bare"]
    assert result["harnessed"]["evidence"]["cases_total"] == 6
    assert result["harnessed"]["score"] == 1.0
