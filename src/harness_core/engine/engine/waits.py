"""Durable waits: open, signal inbox, and the tick pass (approval poll, event release, timers).

A wait never blocks a worker: the run goes to `waiting` and `tick()` releases it. Every state
change is one store call conditional on the run's epoch and state, so a late or duplicate
release (a second tick, a crashed tick re-run) is rejected and ignored.
"""

from dataclasses import replace

from harness_core.engine import states
from harness_core.engine.audit_events import approval_event
from harness_core.engine.errors import StaleEpoch
from harness_core.engine.models import Signal, Timer, Wait
from harness_core.engine.ports import Approvals, Clock, Metrics, Store
from harness_core.engine.testkit.crash import CrashInjector
from harness_core.logger import get_logger

from .runs import fence, load
from .wait_kinds import KINDS, Verdict, next_wait_id, validate_wait

log = get_logger(__name__)
_TIMEOUT = ":timeout"


class Waits:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        approvals: Approvals | None,
        crash: CrashInjector,
        metrics: Metrics,
    ) -> None:
        self._store, self._clock, self._approvals, self._crash = store, clock, approvals, crash
        self._metrics = metrics

    def open(
        self, run_id: str, epoch: int, kind: str, target: str, timeout_s: float | None, policy: str
    ) -> Wait:
        run = fence(self._store, run_id, epoch)
        spec = validate_wait(kind, timeout_s, policy)
        now = self._clock.now()
        wait_id = next_wait_id(
            self._store, run_id
        )  # stable across a crash and retry: ask is keyed on it
        wait = Wait(
            wait_id,
            run_id,
            kind,
            target,
            spec.open(self._store, self._approvals, run, target, wait_id),
            None if timeout_s is None else now + timeout_s,
            policy,
            created_at=now,
        )
        verdict = spec.poll(self._store, self._approvals, wait, run)
        self._crash.at("wait.before_write")
        if verdict:  # already decided (e.g. a signal sent before the wait): run keeps running
            return self._settle(wait, run, verdict, states.RUNNING)
        if wait.timeout_at is not None:
            self._store.put_timer(
                Timer(wait.wait_id + _TIMEOUT, run_id, wait.timeout_at, "wait_timeout")
            )
        waiting = replace(run, state=states.WAITING, reason=kind, updated_at=now)
        self._store.put_wait_and_run(
            wait, waiting, epoch, states.RUNNING, event=approval_event(run, wait, now)
        )
        self._crash.at("wait.after_write")
        self._metrics.incr("waits_opened_total", kind=kind)
        log.info(
            "wait_opened",
            trace_id=run_id,
            span_id=wait.wait_id,
            kind=kind,
            request_id=wait.request_id,
        )
        return wait

    def signal(self, run_id: str, name: str, signal_id: str, payload_ref: str | None) -> None:
        """Idempotent on (run_id, signal_id): the first delivery wins, repeats are dropped."""
        load(self._store, run_id)
        fresh = self._store.add_signal(
            Signal(signal_id, run_id, name, payload_ref, received_at=self._clock.now())
        )
        log.info("signal_received", trace_id=run_id, signal_id=signal_id, duplicate=not fresh)
        if fresh and (wait := self._store.get_wait(run_id)):
            self._release_if_decided(wait)

    def tick(self) -> None:
        for wait in self._store.pending_waits():
            self._release_if_decided(wait)
        for timer in self._store.due_timers(self._clock.now()):
            if timer.purpose == "wait_timeout":
                self._fire(timer)

    def _release_if_decided(self, wait: Wait) -> None:
        run = self._store.get_run(wait.run_id)
        if wait.state != "pending" or run is None or run.state != states.WAITING:
            return
        verdict = KINDS[wait.kind].poll(self._store, self._approvals, wait, run)
        if verdict:
            self._settle_late(wait, run, verdict)

    def _fire(self, timer: Timer) -> None:
        wait = self._store.get_wait(timer.run_id)
        run = self._store.get_run(timer.run_id)
        if (
            wait
            and run
            and wait.state == "pending"
            and run.state == states.WAITING
            and timer.timer_id == wait.wait_id + _TIMEOUT
        ):
            self._settle_late(wait, run, KINDS[wait.kind].on_timeout(wait))
        self._store.put_timer(replace(timer, fired=True))

    def _settle_late(self, wait: Wait, run, verdict: Verdict) -> None:
        self._crash.at("release.before_write")
        try:
            self._settle(wait, run, verdict, states.WAITING)
        except StaleEpoch:
            log.info("wait_already_settled", trace_id=run.run_id, wait_id=wait.wait_id)

    def _settle(self, wait: Wait, run, verdict: Verdict, from_state: str) -> Wait:
        failed = verdict.run_state == states.FAILED
        target = (
            states.FAILED
            if failed
            else (states.RUNNING if from_state == states.RUNNING else states.QUEUED)
        )
        if target != from_state:
            states.validate_transition(from_state, target)
        done = replace(
            wait, state=verdict.wait_state, decision=verdict.decision, approver=verdict.approver
        )
        moved = replace(run, state=target, reason=verdict.reason, updated_at=self._clock.now())
        self._store.put_wait_and_run(
            done,
            moved,
            run.epoch,
            from_state,
            verdict.signal_id,
            event=approval_event(run, done, moved.updated_at),
        )
        self._metrics.incr("waits_settled_total", kind=wait.kind, outcome=done.state)
        self._metrics.observe(
            "wait_duration_s", self._clock.now() - wait.created_at, kind=wait.kind
        )
        log.info(
            "wait_settled",
            trace_id=run.run_id,
            span_id=wait.wait_id,
            kind=wait.kind,
            wait_state=done.state,
            decision=done.decision,
            run_state=target,
            reason=verdict.reason,
        )
        return done
