"""Adapter behaviour against a mock transport: no OPA server and no network are needed."""

import pytest

from harness_core.kernel.contracts import RiskTier, ToolCall
from harness_core.kernel.policy import OpaPolicy

httpx = pytest.importorskip("httpx")

CALL = ToolCall(id="c", name="shell", arguments={"argv": ["ls"]})


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_sends_structured_input_and_returns_decision():
    seen = {}

    def handler(req):
        seen["body"] = req.read()
        return httpx.Response(200, json={"result": "allow"})

    policy = OpaPolicy("http://opa.test/v1/data/x", client(handler))
    assert policy.decide(CALL, RiskTier.READ) == "allow"
    body = seen["body"].replace(b" ", b"")
    assert b'"risk":"read"' in body and b'"tool":"shell"' in body


@pytest.mark.parametrize(
    "response",
    [httpx.Response(200, json={"result": "ask"}), httpx.Response(200, json={"result": "deny"})],
)
def test_ask_and_deny_pass_through(response):
    policy = OpaPolicy("http://opa.test", client(lambda r: response))
    assert policy.decide(CALL, RiskTier.READ) == response.json()["result"]


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(200, json={}),
        httpx.Response(200, json={"result": True}),
        httpx.Response(200, json={"result": "maybe"}),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json=[1]),
    ],
)
def test_fails_closed_on_bad_answers(response):
    policy = OpaPolicy("http://opa.test", client(lambda r: response))
    assert policy.decide(CALL, RiskTier.READ) == "deny"


def test_fails_closed_on_timeout_and_connect_error():
    def timeout(req):
        raise httpx.ReadTimeout("slow")

    def refused(req):
        raise httpx.ConnectError("down")

    assert OpaPolicy("http://opa.test", client(timeout)).decide(CALL, RiskTier.READ) == "deny"
    assert OpaPolicy("http://opa.test", client(refused)).decide(CALL, RiskTier.READ) == "deny"


def test_url_from_env_and_missing_is_loud(monkeypatch):
    monkeypatch.delenv("HARNESS_OPA_URL", raising=False)
    with pytest.raises(ValueError, match="HARNESS_OPA_URL"):
        OpaPolicy.from_env()
    monkeypatch.setenv("HARNESS_OPA_URL", "http://opa.test/v1/data/x")
    ok = client(lambda r: httpx.Response(200, json={"result": "allow"}))
    assert OpaPolicy.from_env(ok).decide(CALL, RiskTier.READ) == "allow"


def test_empty_url_is_rejected():
    with pytest.raises(ValueError, match="HARNESS_OPA_URL"):
        OpaPolicy("")
