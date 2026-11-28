import httpx
import pytest
import structlog

from harness_core.kernel.provider import ProviderError

from .support import SECRET, err, ok

MSG = [{"role": "user", "content": "hi"}]


@pytest.mark.parametrize(
    "status,kind,extra",
    [
        (429, "rate_limit", "rate"),
        (502, "provider_unreachable", "x"),
        (504, "timeout", "x"),
        (401, "auth", "x"),
        (403, "forbidden", "x"),
        (400, "context_overflow", "prompt is too long: context window"),
        (400, "bad_request", "nope"),
    ],
)
def test_classes(make, status, kind, extra):
    provider, _, _ = make([err(status, message=extra)] * 5)
    with pytest.raises(ProviderError) as e:
        provider.complete(MSG, [])
    assert e.value.kind == kind


def test_malformed_response(make):
    provider, _, _ = make([httpx.Response(200, text="not json")])
    with pytest.raises(ProviderError) as e:
        provider.complete(MSG, [])
    assert e.value.kind == "malformed_response"


def test_timeout_and_connect_error_are_retried(make):
    provider, seen, _ = make([httpx.ReadTimeout("t"), httpx.ConnectError("c"), ok("done")])
    assert provider.complete(MSG, [])["content"] == "done" and len(seen) == 3


def test_rate_limit_honours_retry_after(make):
    provider, _, sleeps = make([err(429, headers={"retry-after": "7"}), ok("x")])
    provider.complete(MSG, [])
    assert sleeps == [7.0]


def test_backoff_exponential_and_capped(make):
    provider, seen, sleeps = make([err(502)] * 3)
    with pytest.raises(ProviderError):
        provider.complete(MSG, [])
    assert sleeps == [1, 2] and len(seen) == 3


@pytest.mark.parametrize("status", [401, 403, 400])
def test_never_retried(make, status):
    provider, seen, sleeps = make([err(status)] * 3)
    with pytest.raises(ProviderError):
        provider.complete(MSG, [])
    assert len(seen) == 1 and sleeps == []


def test_token_never_in_logs_or_exceptions(make):
    provider, seen, _ = make([err(401, message=f"bad {SECRET}")])
    with structlog.testing.capture_logs() as logs, pytest.raises(ProviderError) as e:
        provider.complete(MSG, [{"type": "function", "function": {"name": "t"}}])
    assert seen[0].headers["authorization"] == f"Bearer {SECRET}"
    assert SECRET not in repr(logs) + repr(e.value) + str(e.value)
