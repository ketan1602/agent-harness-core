import httpx
import pytest

from harness_core.kernel.provider import OpenAICompatProvider, RetryPolicy
from tests.kernel.provider.support import SECRET


@pytest.fixture
def make():
    """Builds the real OpenAICompatProvider over an httpx.MockTransport that replays `responses`."""

    def build(responses, **kw):
        seen, sleeps, queue = [], [], list(responses)

        def handler(request):
            seen.append(request)
            item = queue.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        retry = RetryPolicy(max_attempts=3, base_delay=1, max_delay=10, sleep=sleeps.append)
        client = httpx.Client(transport=httpx.MockTransport(handler))
        provider = OpenAICompatProvider(
            "http://gw/v1", lambda: SECRET, "m", client=client, retry=retry, **kw
        )
        return provider, seen, sleeps

    return build
