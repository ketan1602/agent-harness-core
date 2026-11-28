"""Durable Store implementations, one sub-package per backend (for example `postgres`).

The in-memory store lives in `harness_core.engine.testkit` and is for tests and local use.
Backends are imported explicitly (`harness_core.engine.stores.postgres`), never from here,
so installing a backend's driver stays optional.
"""
