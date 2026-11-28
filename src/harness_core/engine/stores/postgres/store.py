"""PostgresStore: the Store and LeaseStore ports over Postgres."""

from .events import EventsMixin

_TABLES = ("runs", "steps", "waits", "signals", "timers", "leases")


class PostgresStore(EventsMixin):
    def dump(self) -> list[dict]:
        """Every stored record, for content scans."""
        records = [dict(r) for t in _TABLES for r in self._all(f"SELECT * FROM {t}")]
        outbox = self._all("SELECT outbox_id, payload FROM outbox ORDER BY outbox_id")
        return records + [dict(o["payload"], outbox_id=o["outbox_id"]) for o in outbox]
