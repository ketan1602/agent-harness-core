from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from harness_core.testing.fake_endpoint import FakeEndpoint
from harness_core.testing.fake_llm import FakeLLM


@pytest.fixture
def fake_endpoint(monkeypatch):
    """A real local HTTP endpoint for tests that drive a framework."""
    server = FakeEndpoint()
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", server.base_url)
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture(autouse=True)
def fake_llm(monkeypatch, request):
    """No test reaches the real API: the client is replaced, unless the test runs a real local endpoint."""
    if "fake_endpoint" in request.fixturenames:
        yield None
        return
    llm = FakeLLM()
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.test/v1")
    client = MagicMock()
    client.chat.completions.create = llm.create
    with patch("openai.AsyncOpenAI", return_value=client):
        yield llm
