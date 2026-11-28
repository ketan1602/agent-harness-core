"""Clock port over the database clock (leases and timers judge time there, not on workers)."""

from .base import PgBase


class DbClock:
    def __init__(self, store: PgBase) -> None:
        self._store = store

    def now(self) -> float:
        return self._store.db_now()
