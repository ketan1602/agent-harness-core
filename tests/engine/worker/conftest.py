"""Fixtures of the worker tests: an engine over the selected store backend."""

import pytest

from tests.engine.support.backends import memory_backend, worker_env

BACKENDS = {"memory": memory_backend}


@pytest.fixture(params=sorted(BACKENDS))
def store_backend(request):
    """(store, clock) for one backend; override this fixture to run the suite on another."""
    return BACKENDS[request.param]()


@pytest.fixture
def env(store_backend):
    return worker_env(*store_backend)
