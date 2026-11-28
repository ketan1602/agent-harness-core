import pytest

from harness_core.kernel.provider import OpenAICompatProvider, RetryPolicy

from .support import SECRET, scripted_client


def pytest_configure(config):
    config.addinivalue_line("markers", "live: makes a real model call; needs LLM_* variables")


@pytest.fixture
def make():
    def build(responses, **kw):
        client, seen = scripted_client(responses)
        sleeps = []
        retry = RetryPolicy(max_attempts=3, base_delay=1, max_delay=10, sleep=sleeps.append)
        provider = OpenAICompatProvider(
            "http://gw/v1", lambda: SECRET, "m", client=client, retry=retry, **kw
        )
        return provider, seen, sleeps

    return build
