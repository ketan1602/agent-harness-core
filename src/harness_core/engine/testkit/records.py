"""In-memory signals, timers and leases: plain keyed records with no cross-record rules."""

from harness_core.engine.models import Lease, Signal, Timer


class RecordsMixin:
    def __init__(self) -> None:
        super().__init__()
        self.signals: dict[tuple[str, str], Signal] = {}
        self.timers: dict[str, Timer] = {}
        self.leases: dict[str, Lease] = {}

    def put_signal(self, signal: Signal) -> None:
        self.signals[(signal.run_id, signal.signal_id)] = signal

    def add_signal(self, signal: Signal) -> bool:
        key = (signal.run_id, signal.signal_id)
        if key in self.signals:
            return False
        self.signals[key] = signal
        return True

    def list_signals(self, run_id: str) -> list[Signal]:
        return [s for (rid, _), s in self.signals.items() if rid == run_id]

    def put_timer(self, timer: Timer) -> None:
        self.timers[timer.timer_id] = timer

    def due_timers(self, now: float) -> list[Timer]:
        return [t for t in self.timers.values() if not t.fired and t.due_at <= now]

    def put_lease(self, lease: Lease) -> None:
        self.leases[lease.run_id] = lease

    def get_lease(self, run_id: str) -> Lease | None:
        return self.leases.get(run_id)
