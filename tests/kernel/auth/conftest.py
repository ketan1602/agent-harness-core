import pytest

from harness_core.kernel.auth import clear_discovery_cache

from .support import CLIENT_ID, CLIENT_SECRET, TokenServer


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def server():
    srv = TokenServer().start()
    yield srv
    srv.stop()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture(autouse=True)
def _fresh_discovery_cache():
    clear_discovery_cache()
    yield
    clear_discovery_cache()


@pytest.fixture
def creds():
    return CLIENT_ID, CLIENT_SECRET
