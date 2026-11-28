"""Fixtures for the fake-connection tests; `store` here shadows the real-server one."""

import pytest

from harness_core.engine.models import Run, Step, Usage
from harness_core.engine.stores.postgres import PostgresStore
from tests.engine.postgres.fakes import Recorder

RUN = Run("r1", "o1", "a1", "wf", created_at=1.0, updated_at=2.0, usage=Usage(1, 5, 0.5))
STEP = Step("r1", 1, "s1", "k", True, started_at=1.0)


@pytest.fixture
def rec():
    return Recorder()


@pytest.fixture
def store(rec):
    """A PostgresStore over the recording connection."""
    return PostgresStore("dsn-placeholder", connect=rec.connect)
