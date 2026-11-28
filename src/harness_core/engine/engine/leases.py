"""Leases: claim, heartbeat, and expiry reclaim. Clock port only."""

from dataclasses import replace

from harness_core.engine import states
from harness_core.engine.models import Lease, Run
from harness_core.engine.ports import Clock, LeaseStore, Store
from harness_core.logger import get_logger

from .fairness import pick_next
from .runs import fence, transition

log = get_logger(__name__)


class Leases:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        ttl_s: float,
        owner_limit: int | None = None,
        yield_s: float = 5.0,
    ) -> None:
        self._store, self._clock, self._ttl = store, clock, ttl_s
        self._limit, self._yield = owner_limit, yield_s

    def claim(self, worker_id: str) -> Lease | None:
        if isinstance(self._store, LeaseStore):  # database clock and atomic claim
            return self._store.claim_next(worker_id, self._ttl, self._limit, self._yield)
        picked = pick_next(
            self._store.list_runs(state=states.QUEUED),
            self._store.list_runs(state=states.RUNNING),
            self._limit,
            self._yield,
        )
        if picked is None:
            return None
        run = transition(self._store, self._clock, picked, states.RUNNING, epoch=picked.epoch + 1)
        lease = Lease(run.run_id, worker_id, run.epoch, self._clock.now() + self._ttl)
        self._store.put_lease(lease)
        log.info("lease_claimed", trace_id=run.run_id, worker_id=worker_id, epoch=run.epoch)
        return lease

    def heartbeat(self, run_id: str, epoch: int) -> Lease:
        fence(self._store, run_id, epoch)  # StaleEpoch, or RunCancelled when a cancel is pending
        if isinstance(self._store, LeaseStore):
            return self._store.renew_lease(run_id, epoch, self._ttl)
        old = self._store.get_lease(run_id)
        lease = replace(old, expires_at=self._clock.now() + self._ttl)
        self._store.put_lease(lease)
        return lease

    def expired_runs(self) -> list[Run]:
        if isinstance(self._store, LeaseStore):
            return self._store.expired_runs()
        now = self._clock.now()
        found = []
        for run in self._store.list_runs(state=states.RUNNING):
            lease = self._store.get_lease(run.run_id)
            if lease is None or lease.expires_at <= now:
                found.append(run)
        return found
