"""Shared fixture for the engine unit tests."""

import pytest

from harness_core.engine.engine import Engine
from harness_core.engine.testkit import CrashInjector, FakeClock, InMemoryStore

TTL = 30


@pytest.fixture
def ctx():
    c = {"store": InMemoryStore(), "clock": FakeClock(), "crash": CrashInjector()}
    c["engine"] = Engine(lease_ttl_s=TTL, **c)
    return c
