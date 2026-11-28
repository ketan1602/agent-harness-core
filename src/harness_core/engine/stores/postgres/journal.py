"""Steps: upsert on (run_id, seq), fenced by the run's epoch and state."""

from harness_core.engine.models import Run, Step

from .codec import to_model
from .runs import RunsMixin, stale

_COLS = (
    "run_id", "seq", "name", "idempotency_key", "idempotent", "state", "result_ref",
    "result_hash", "attempt", "error_code", "started_at", "finished_at",
)  # fmt: skip
_VALS = ", ".join(f"%({c})s" for c in _COLS)
_SET = ", ".join(f"{c} = %({c})s" for c in _COLS[2:])
_UPSERT = (
    f"INSERT INTO steps ({', '.join(_COLS)}) VALUES ({_VALS}) "
    f"ON CONFLICT (run_id, seq) DO UPDATE SET {_SET}"
)
# Row lock on the run makes the check and the write one atomic unit against reclaim.
_LOCK = "SELECT 1 FROM runs WHERE run_id = %s AND epoch = %s AND state = 'running' FOR SHARE"
_USAGE = (
    "UPDATE runs SET usage_steps = %s, usage_tokens = %s, usage_cost = %s, "
    "updated_at = %s WHERE run_id = %s AND epoch = %s AND state = 'running'"
)


class JournalMixin(RunsMixin):
    def put_step(self, step: Step, epoch: int | None = None) -> None:
        with self._tx() as conn:
            if epoch is not None and conn.execute(_LOCK, (step.run_id, epoch)).fetchone() is None:
                raise stale(step.run_id, epoch)
            conn.execute(_UPSERT, step.__dict__)

    def put_step_and_run(self, step: Step, run: Run, epoch: int) -> None:
        usage = (run.usage.steps, run.usage.tokens, run.usage.cost, run.updated_at)
        with self._tx() as conn:
            hit = conn.execute(_USAGE, (*usage, run.run_id, epoch))
            if hit.rowcount != 1:
                raise stale(run.run_id, epoch)
            conn.execute(_UPSERT, step.__dict__)

    def list_steps(self, run_id: str) -> list[Step]:
        rows = self._all("SELECT * FROM steps WHERE run_id = %s ORDER BY seq", (run_id,))
        return [to_model(Step, r) for r in rows]
