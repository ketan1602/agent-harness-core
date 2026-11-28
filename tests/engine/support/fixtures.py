"""Store-independent fixtures of the conformance suite, importable by other backends.

A conftest that defines `store_backend` (yielding `(store, clock)`) and imports `env` and
`make_engine` from here runs the whole conformance suite on that store.
"""

import pytest

from harness_core.engine.engine import Engine
from tests.engine.support.backends import conformance_env


@pytest.fixture
def make_engine():
    """Factory: make_engine(**env) returns an Engine; calling it twice on one store restarts."""

    def factory(**kwargs):
        return Engine(**kwargs)

    return factory


@pytest.fixture
def env(store_backend):
    """Fresh fakes shared by an engine (and its restarts), over the selected store."""
    return conformance_env(*store_backend)
