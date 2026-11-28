"""The API tests, unchanged, over the Postgres store (skipped without a DSN)."""

import importlib

_module = importlib.import_module("tests.engine.api.test_api")
globals().update({n: v for n, v in vars(_module).items() if n.startswith("test_")})
