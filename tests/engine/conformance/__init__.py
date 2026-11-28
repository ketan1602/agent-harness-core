"""Conformance suite for the engine ports: the 12 numbered behaviours plus their extensions.

Every test takes the store from the `store_backend` fixture, so another store implementation
runs the identical suite by importing these modules (listed in SUITE_MODULES) into a directory
whose conftest defines `store_backend` and imports `env` and `make_engine` from
tests.engine.support.fixtures. Test bodies never name a concrete store.
"""

SUITE_MODULES = (
    "test_journal",
    "test_waits",
    "test_waits_extra",
    "test_waits_recovery",
    "test_lifecycle",
    "test_lifecycle_extra",
    "test_audit",
    "test_audit_extra",
)
