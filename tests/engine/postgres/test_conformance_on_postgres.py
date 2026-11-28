"""The shared conformance suite, unchanged, over the Postgres store.

The test modules of tests/engine/conformance are imported here so that pytest collects the same
functions with this directory's `store_backend` fixture (Postgres; skipped without a DSN).
"""

import importlib

from tests.engine.conformance import SUITE_MODULES


def _adopt(module_name: str) -> None:
    module = importlib.import_module(f"tests.engine.conformance.{module_name}")
    for name, value in vars(module).items():
        if name.startswith("test_") and callable(value):
            globals()[name] = value


for _name in SUITE_MODULES:
    _adopt(_name)
