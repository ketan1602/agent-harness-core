"""Waits, signals, timers and the outbox."""

from harness_core.engine.models import Run, Signal, Timer, Wait

from .codec import to_model
from .leases import LeasesMixin
from .outbox import insert_event
from .runs import stale


def _upsert(table: str, conflict: str, cols: tuple[str, ...]) -> str:
    vals = ", ".join(f"%({c})s" for c in cols)
    sets = ", ".join(f"{c} = %({c})s" for c in cols if c not in conflict.split(", "))
    return (
        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({vals}) "
        f"ON CONFLICT ({conflict}) DO UPDATE SET {sets}"
    )


_WAIT = _upsert("waits", "run_id", tuple(Wait.__dataclass_fields__))
_SIGNAL = _upsert("signals", "run_id, signal_id", tuple(Signal.__dataclass_fields__))
_SIGNAL_NEW = _SIGNAL.split(" DO UPDATE")[0] + " DO NOTHING"
_MOVE = (
    "UPDATE runs SET state = %s, reason = %s, updated_at = %s "
    "WHERE run_id = %s AND epoch = %s AND state = %s"
)
_TIMER = _upsert("timers", "timer_id", tuple(Timer.__dataclass_fields__))
_DELIVER = "UPDATE signals SET delivered = true WHERE run_id = %s AND signal_id = %s"


class EventsMixin(LeasesMixin):
    def put_wait(self, wait: Wait) -> None:
        self._one(_WAIT, wait.__dict__)

    def put_wait_and_run(
        self,
        wait: Wait,
        run: Run,
        epoch: int,
        from_state: str,
        signal_id: str | None = None,
        event: dict | None = None,
    ) -> None:
        move = (run.state, run.reason, run.updated_at, run.run_id, epoch, from_state)
        with self._tx() as conn:
            if conn.execute(_MOVE, move).rowcount != 1:
                raise stale(run.run_id, epoch)
            conn.execute(_WAIT, wait.__dict__)
            if signal_id is not None:
                conn.execute(_DELIVER, (run.run_id, signal_id))
            if event is not None:
                insert_event(conn, event)

    def get_wait(self, run_id: str) -> Wait | None:
        row = self._one("SELECT * FROM waits WHERE run_id = %s", (run_id,))
        return to_model(Wait, row) if row else None

    def pending_waits(self) -> list[Wait]:
        rows = self._all("SELECT * FROM waits WHERE state = 'pending' ORDER BY created_at")
        return [to_model(Wait, r) for r in rows]

    def put_signal(self, signal: Signal) -> None:
        self._one(_SIGNAL, signal.__dict__)

    def add_signal(self, signal: Signal) -> bool:
        with self._tx() as conn:
            return conn.execute(_SIGNAL_NEW, signal.__dict__).rowcount == 1

    def list_signals(self, run_id: str) -> list[Signal]:
        rows = self._all(
            "SELECT * FROM signals WHERE run_id = %s ORDER BY received_at, signal_id", (run_id,)
        )
        return [to_model(Signal, r) for r in rows]

    def put_timer(self, timer: Timer) -> None:
        self._one(_TIMER, timer.__dict__)

    def due_timers(self, now: float) -> list[Timer]:
        rows = self._all(
            "SELECT * FROM timers WHERE NOT fired AND due_at <= %s ORDER BY due_at", (now,)
        )
        return [to_model(Timer, r) for r in rows]
