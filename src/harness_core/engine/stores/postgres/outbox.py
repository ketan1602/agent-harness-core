"""Outbox: rows written with state changes (see migration 003), claimed and settled by the relay."""

from harness_core.engine.redaction import assert_content_free

from . import _pg
from .base import PgBase

_CLAIM = """
WITH c AS (SELECT outbox_id FROM outbox WHERE NOT sent AND NOT dead AND claimed_at IS NULL
           AND next_at <= %s ORDER BY outbox_id LIMIT %s FOR UPDATE SKIP LOCKED)
UPDATE outbox o SET claimed_at = %s FROM c WHERE o.outbox_id = c.outbox_id
RETURNING o.outbox_id, o.payload, o.attempts"""


def insert_event(conn, event: dict) -> int:
    """Guarded insert on an open transaction (so it commits with the state change)."""
    assert_content_free(event, "event")
    cur = conn.execute(
        "INSERT INTO outbox (payload) VALUES (%s) RETURNING outbox_id", (_pg.jsonb(event),)
    )
    return cur.fetchone()["outbox_id"]


class OutboxMixin(PgBase):
    def outbox_add(self, event: dict) -> int:
        with self._tx() as conn:
            return insert_event(conn, event)

    def outbox_pending(self) -> list[dict]:
        rows = self._all("SELECT outbox_id, payload FROM outbox WHERE NOT sent ORDER BY outbox_id")
        return [dict(r["payload"], outbox_id=r["outbox_id"]) for r in rows]

    def outbox_claim(self, now: float, limit: int) -> list[dict]:
        rows = sorted(self._all(_CLAIM, (now, limit, now)), key=lambda r: r["outbox_id"])
        return [dict(r["payload"], outbox_id=r["outbox_id"], attempts=r["attempts"]) for r in rows]

    def outbox_mark_sent(self, outbox_id: int) -> None:
        self._one(
            "UPDATE outbox SET sent = true, claimed_at = NULL WHERE outbox_id = %s", (outbox_id,)
        )

    def outbox_fail(self, outbox_id: int, next_at: float, dead: bool = False) -> None:
        self._one(
            "UPDATE outbox SET attempts = attempts + 1, next_at = %s, claimed_at = NULL, "
            "dead = %s WHERE outbox_id = %s",
            (next_at, dead, outbox_id),
        )

    def outbox_sweep(self, now: float, stale_s: float) -> int:
        return self._rowcount(
            "UPDATE outbox SET claimed_at = NULL WHERE NOT sent "
            "AND claimed_at IS NOT NULL AND claimed_at <= %s",
            (now - stale_s,),
        )
