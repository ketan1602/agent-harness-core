"""Runs: upsert (optionally fenced), reads."""

from harness_core.engine.errors import DuplicateRun, StaleEpoch
from harness_core.engine.models import Run
from harness_core.logger import get_logger

from . import _pg
from .codec import RUN_COLS, run_params, to_run
from .outbox import OutboxMixin, insert_event

log = get_logger(__name__)
_COLS = ", ".join(RUN_COLS)
_VALS = ", ".join(f"%({c})s" for c in RUN_COLS)
_SET = ", ".join(f"{c} = %({c})s" for c in RUN_COLS[1:])
_UPSERT = f"INSERT INTO runs ({_COLS}) VALUES ({_VALS}) ON CONFLICT (run_id) DO UPDATE SET {_SET}"
# Fenced writes touch only state, reason, epoch and updated_at: never usage totals.
_FENCED = (
    "UPDATE runs SET state = %(state)s, reason = %(reason)s, epoch = %(epoch)s, "
    "updated_at = %(updated_at)s WHERE run_id = %(run_id)s AND epoch = %(fence)s "
    "AND state = 'running'"
)
_MOVE = (
    "UPDATE runs SET state = %s, reason = %s, updated_at = %s "
    "WHERE run_id = %s AND epoch = %s AND state = %s"
)
_STOPPABLE = (
    "SELECT * FROM runs WHERE state IN ('queued', 'running', 'waiting') AND ("
    "cancel_requested_at IS NOT NULL OR deadline_at <= %(now)s "
    "OR created_at + max_wall_s <= %(now)s) ORDER BY created_at, run_id"
)
_LIVE = "('queued', 'running', 'waiting')"


def stale(run_id: str, epoch: int) -> StaleEpoch:
    log.warning("fencing_rejected", trace_id=run_id, span_id=run_id, epoch=epoch)
    return StaleEpoch(f"{run_id}: epoch {epoch} is not current or run is not running")


class RunsMixin(OutboxMixin):
    def move_run(self, run: Run, epoch: int, from_state: str) -> None:
        params = (run.state, run.reason, run.updated_at, run.run_id, epoch, from_state)
        if self._rowcount(_MOVE, params) != 1:
            raise stale(run.run_id, epoch)

    def request_cancel(self, run_id: str, at: float) -> None:
        self._one(
            "UPDATE runs SET cancel_requested_at = %s WHERE run_id = %s AND "
            f"cancel_requested_at IS NULL AND state IN {_LIVE}",
            (at, run_id),
        )

    def list_children(self, run_id: str) -> list[Run]:
        sql = "SELECT * FROM runs WHERE parent_run_id = %s ORDER BY created_at, run_id"
        return [to_run(r) for r in self._all(sql, (run_id,))]

    def stoppable_runs(self, now: float) -> list[Run]:
        return [to_run(r) for r in self._all(_STOPPABLE, {"now": now})]

    def put_run(self, run: Run, epoch: int | None = None, event: dict | None = None) -> None:
        params = run_params(run)
        with self._tx() as conn:
            if epoch is None:
                self._upsert_run(conn, run, params)
            elif conn.execute(_FENCED, params | {"fence": epoch}).rowcount != 1:
                raise stale(run.run_id, epoch)
            if event is not None:
                insert_event(conn, event)

    @staticmethod
    def _upsert_run(conn, run: Run, params: dict) -> None:
        try:
            conn.execute(_UPSERT, params)
        except _pg.unique_violation() as exc:  # (owner, dedupe_key); run_id conflicts upsert
            raise DuplicateRun(f"{run.owner}/{run.dedupe_key}") from exc

    def get_run(self, run_id: str) -> Run | None:
        row = self._one("SELECT * FROM runs WHERE run_id = %s", (run_id,))
        return to_run(row) if row else None

    def list_runs(self, owner: str | None = None, state: str | None = None) -> list[Run]:
        rows = self._all(
            "SELECT * FROM runs WHERE (%(o)s::text IS NULL OR owner = %(o)s) "
            "AND (%(s)s::text IS NULL OR state = %(s)s) ORDER BY created_at, run_id",
            {"o": owner, "s": state},
        )
        return [to_run(r) for r in rows]

    def find_by_dedupe(self, owner: str, key: str) -> Run | None:
        row = self._one("SELECT * FROM runs WHERE owner = %s AND dedupe_key = %s", (owner, key))
        return to_run(row) if row else None
