"""The API tests run on the in-memory store; another directory may define its own `store_backend`."""

import pytest

from tests.engine.api.fixtures import api  # noqa: F401 - fixture
from tests.engine.support.backends import memory_backend


@pytest.fixture(params=["memory"])
def store_backend(request):
    return memory_backend()
