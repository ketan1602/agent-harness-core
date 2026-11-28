"""Connection plumbing: one short-lived connection (one transaction) per call."""

import os
from collections.abc import Callable
from contextlib import contextmanager

from . import _pg

DSN_ENV = "HARNESS_ENGINE_DATABASE_URL"


def resolve_dsn(dsn: str | None = None) -> str:
    """The DSN comes from the argument or the environment; absence is a loud error."""
    found = dsn or os.environ.get(DSN_ENV)
    if not found:
        raise RuntimeError(f"{DSN_ENV} must be set (see .env.example)")
    return found


class PgBase:
    def __init__(self, dsn: str | None = None, connect: Callable | None = None) -> None:
        """`connect(dsn)` must return a context manager yielding a connection (tests inject one)."""
        self._dsn = resolve_dsn(dsn)
        self._connect = connect or _pg.connect

    @contextmanager
    def _tx(self):
        """Yield a connection; commit on success, roll back on error."""
        with self._connect(self._dsn) as conn:
            yield conn

    def _one(self, sql: str, params=None) -> dict | None:
        with self._tx() as conn:
            cur = conn.execute(sql, params)
            return cur.fetchone() if cur.description else None

    def ping(self) -> None:
        """Readiness probe: raises when the database is unreachable."""
        self._one("SELECT 1")

    def db_now(self) -> float:
        return self._one("SELECT engine_now() AS t")["t"]

    def _rowcount(self, sql: str, params=None) -> int:
        with self._tx() as conn:
            return conn.execute(sql, params).rowcount

    def _all(self, sql: str, params=None) -> list[dict]:
        with self._tx() as conn:
            return conn.execute(sql, params).fetchall()
