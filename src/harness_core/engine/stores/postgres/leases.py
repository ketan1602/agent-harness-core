"""Claim, renew and expiry on the database clock (engine_now())."""

from harness_core.engine.models import Lease, Run

from .codec import to_model, to_run
from .journal import JournalMixin
from .runs import stale

# Fair FIFO (mirrors engine/fairness.py): the first fresh run (epoch 0, by created_at) and the
# first resumed run (epoch > 0, by updated_at + yield) compete on one key. Cancel-flagged runs
# and owners at their running limit are skipped. One statement: lock one queued run (skipping
# locked ones), bump epoch, upsert the lease.
_OK = (
    "cancel_requested_at IS NULL AND (%(lim)s::int IS NULL OR (SELECT count(*) FROM runs x "
    "WHERE x.owner = r.owner AND x.state = 'running') < %(lim)s::int)"
)
_CLAIM = f"""
WITH fresh AS (
  SELECT run_id, created_at AS k, 0 AS b FROM runs r WHERE state = 'queued' AND epoch = 0
  AND {_OK} ORDER BY created_at, run_id FOR UPDATE SKIP LOCKED LIMIT 1),
resumed AS (
  SELECT run_id, updated_at + %(y)s AS k, 1 AS b FROM runs r WHERE state = 'queued'
  AND epoch > 0 AND {_OK} ORDER BY updated_at, run_id FOR UPDATE SKIP LOCKED LIMIT 1),
pick AS (
  SELECT run_id FROM (SELECT * FROM fresh UNION ALL SELECT * FROM resumed) u
  ORDER BY k, b, run_id LIMIT 1),
bumped AS (
  UPDATE runs SET state = 'running', epoch = epoch + 1, reason = '', updated_at = engine_now()
  FROM pick WHERE runs.run_id = pick.run_id RETURNING runs.run_id, runs.epoch)
INSERT INTO leases (run_id, worker_id, epoch, expires_at)
SELECT run_id, %(w)s, epoch, engine_now() + %(ttl)s FROM bumped
ON CONFLICT (run_id) DO UPDATE SET worker_id = excluded.worker_id, epoch = excluded.epoch,
  expires_at = excluded.expires_at
RETURNING *"""
_CLAIM_LOCK = 7_204_002  # serialises claims when an owner limit is set, so the count is exact
_RENEW = """
UPDATE leases l SET expires_at = engine_now() + %s FROM runs r
WHERE l.run_id = %s AND r.run_id = l.run_id AND r.epoch = %s AND r.state = 'running'
RETURNING l.*"""
_EXPIRED = """
SELECT r.* FROM runs r LEFT JOIN leases l USING (run_id)
WHERE r.state = 'running' AND (l.run_id IS NULL OR l.expires_at <= engine_now())"""
_PUT = (
    "INSERT INTO leases (run_id, worker_id, epoch, expires_at) "
    "VALUES (%(run_id)s, %(worker_id)s, %(epoch)s, %(expires_at)s) "
    "ON CONFLICT (run_id) DO UPDATE SET worker_id = excluded.worker_id, "
    "epoch = excluded.epoch, expires_at = excluded.expires_at"
)


class LeasesMixin(JournalMixin):
    def claim_next(
        self, worker_id: str, ttl_s: float, owner_limit: int | None = None, yield_s: float = 0.0
    ) -> Lease | None:
        params = {"w": worker_id, "ttl": ttl_s, "lim": owner_limit, "y": yield_s}
        with self._tx() as conn:
            if owner_limit is not None:
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (_CLAIM_LOCK,))
            row = conn.execute(_CLAIM, params).fetchone()
        return to_model(Lease, row) if row else None

    def renew_lease(self, run_id: str, epoch: int, ttl_s: float) -> Lease:
        row = self._one(_RENEW, (ttl_s, run_id, epoch))
        if row is None:
            raise stale(run_id, epoch)
        return to_model(Lease, row)

    def expired_runs(self) -> list[Run]:
        return [to_run(r) for r in self._all(_EXPIRED)]

    def put_lease(self, lease: Lease) -> None:
        self._one(_PUT, lease.__dict__)

    def get_lease(self, run_id: str) -> Lease | None:
        row = self._one("SELECT * FROM leases WHERE run_id = %s", (run_id,))
        return to_model(Lease, row) if row else None
