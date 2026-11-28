"""The worker tests, unchanged, over the Postgres store (skipped without a DSN)."""

import importlib

import pytest

from tests.engine.support.backends import worker_env

_module = importlib.import_module("tests.engine.worker.test_worker")
globals().update({n: v for n, v in vars(_module).items() if n.startswith("test_")})


@pytest.fixture
def env(store_backend):
    return worker_env(*store_backend)
