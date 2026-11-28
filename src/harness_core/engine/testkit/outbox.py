"""In-memory outbox rows: payload plus delivery bookkeeping."""

from harness_core.engine.redaction import assert_content_free


class OutboxMixin:
    def __init__(self) -> None:
        self.outbox: dict[int, dict] = {}
        self._rows: dict[int, dict] = {}

    def outbox_add(self, event: dict) -> int:
        assert_content_free(event, "event")
        outbox_id = len(self.outbox) + 1
        self.outbox[outbox_id] = dict(event, outbox_id=outbox_id)
        self._rows[outbox_id] = {
            "sent": False,
            "dead": False,
            "attempts": 0,
            "next_at": 0.0,
            "claimed_at": None,
        }
        return outbox_id

    def outbox_pending(self) -> list[dict]:
        """Every event not yet delivered (including claimed and rejected ones)."""
        return [e for i, e in self.outbox.items() if not self._rows[i]["sent"]]

    def outbox_claim(self, now: float, limit: int) -> list[dict]:
        """Take due, unclaimed rows for delivery. Each carries `attempts` so far."""
        due = [
            i
            for i, r in self._rows.items()
            if not r["sent"] and not r["dead"] and r["claimed_at"] is None and r["next_at"] <= now
        ][:limit]
        for i in due:
            self._rows[i]["claimed_at"] = now
        return [self.outbox[i] | {"attempts": self._rows[i]["attempts"]} for i in due]

    def outbox_mark_sent(self, outbox_id: int) -> None:
        self._rows[outbox_id].update(sent=True, claimed_at=None)

    def outbox_fail(self, outbox_id: int, next_at: float, dead: bool = False) -> None:
        row = self._rows[outbox_id]
        row.update(attempts=row["attempts"] + 1, next_at=next_at, claimed_at=None, dead=dead)

    def outbox_sweep(self, now: float, stale_s: float) -> int:
        """Release rows claimed by a relay that died before it recorded the outcome."""
        stuck = [
            r
            for r in self._rows.values()
            if not r["sent"] and r["claimed_at"] is not None and r["claimed_at"] <= now - stale_s
        ]
        for row in stuck:
            row["claimed_at"] = None
        return len(stuck)
