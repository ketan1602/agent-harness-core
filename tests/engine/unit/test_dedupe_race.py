"""First-delivery race: two starts with one dedupe key both pass find-then-insert.

The store's unique constraint must not surface as an error.
"""

from harness_core.engine.engine import Engine
from harness_core.engine.testkit import FakeClock, InMemoryStore


class _StaleFindOnce(InMemoryStore):
    """The other delivery commits between this one's find and its insert, deterministically."""

    def __init__(self):
        super().__init__()
        self.interleave = None

    def find_by_dedupe(self, owner, key):
        found = super().find_by_dedupe(owner, key)
        if found is None and self.interleave:
            hook, self.interleave = self.interleave, None
            hook()
        return found


def test_concurrent_first_deliveries_share_one_run():
    store = _StaleFindOnce()
    engine = Engine(store, FakeClock(), 30)
    store.interleave = lambda: engine.start_run("o", "a", "wf", dedupe_key="k")
    loser = engine.start_run("o", "a", "wf", dedupe_key="k")
    assert len(engine.list_runs("o")) == 1 and engine.list_runs("o")[0].run_id == loser.run_id
