"""Test-only Postgres helpers: a store with a movable database clock. Never imported by src."""

import os
from pathlib import Path

import pytest

from harness_core.engine.stores.postgres import PostgresStore, migrate

TEST_DSN_ENV = "HARNESS_ENGINE_TEST_DSN"
_TABLES = ("runs", "steps", "waits", "signals", "timers", "leases", "outbox")
_CLOCK_SQL = (Path(__file__).parent / "clock_offset.sql").read_text()


def require_dsn() -> str:
    """The owner-supplied DSN, or a skip with the reason; never read from anywhere else."""
    dsn = os.environ.get(TEST_DSN_ENV)
    if not dsn:
        pytest.skip(f"{TEST_DSN_ENV} not set: no Postgres server was provided")
    return dsn


class PgTestStore(PostgresStore):
    def advance_db_clock(self, seconds: float) -> None:
        self._one("UPDATE clock_offset SET offset_s = offset_s + %s", (seconds,))


class DbClock:
    """Clock port over the database clock; advance() shifts it."""

    def __init__(self, store: PgTestStore) -> None:
        self._store = store

    def now(self) -> float:
        return self._store.db_now()

    def advance(self, seconds: float) -> None:
        self._store.advance_db_clock(seconds)


def fresh_store(dsn: str) -> PgTestStore:
    """Production migrations, then the test-only clock, then empty tables with offset 0."""
    migrate(dsn)
    store = PgTestStore(dsn)
    store._one(_CLOCK_SQL)
    store._one(f"TRUNCATE {', '.join(_TABLES)} RESTART IDENTITY CASCADE")
    store._one("UPDATE clock_offset SET offset_s = 0")
    return store
