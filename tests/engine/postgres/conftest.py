"""Backend fixtures that run the shared engine suites on Postgres.

`store_backend` yields a fresh store with a movable database clock, or skips the test with a
clear reason when HARNESS_ENGINE_TEST_DSN is not set.
"""

import pytest

from tests.engine.postgres.support import DbClock, fresh_store, require_dsn
from tests.engine.support.fixtures import env, make_engine  # noqa: F401 - fixtures


@pytest.fixture(params=["postgres"])
def store_backend(request):
    """(store, clock) over a freshly migrated and emptied database."""
    store = fresh_store(require_dsn())
    return store, DbClock(store)


@pytest.fixture
def store(store_backend):
    return store_backend[0]


from tests.engine.api.fixtures import api  # noqa: F401 - fixture, re-run on Postgres
