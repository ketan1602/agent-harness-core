"""Fixtures of the conformance suite: `store_backend` is the only store-specific one."""

import pytest

from tests.engine.support.backends import memory_backend
from tests.engine.support.fixtures import env, make_engine  # noqa: F401 - fixtures

BACKENDS = {"memory": memory_backend}


@pytest.fixture(params=sorted(BACKENDS))
def store_backend(request):
    """(store, clock) for one backend; another backend defines its own fixture of this name."""
    return BACKENDS[request.param]()
