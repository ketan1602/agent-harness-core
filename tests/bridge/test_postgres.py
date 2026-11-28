"""The durable approval round trip on a real Postgres store.

Skipped unless HARNESS_ENGINE_TEST_DSN is set (a migrated, throwaway database: the tables are
truncated). The in-memory suites cover the same behaviour; this one proves the engine side of
the bridge (leases, fenced steps, waits, usage) against the production store.
"""

from harness_core.engine.models import Budget
from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.loop import AllowRulesPolicy
from tests.engine.postgres.support import DbClock, fresh_store, require_dsn

from .support import FINAL, CountingTool, Providers, Tools, make_env, reply


def test_approval_round_trip_and_budget_on_postgres():
    store = fresh_store(require_dsn())
    clock = DbClock(store)
    tool = CountingTool("pay", RiskTier.IRREVERSIBLE_WRITE, idempotent=False)
    providers = Providers(reply("pay", {"invoice": 4711}), FINAL)
    env = make_env(store, clock, providers, Tools(tool), AllowRulesPolicy(ask=["pay"]), 3600)
    run = env.start(budget=Budget(max_tokens=100))
    assert env.worker().run_once() == "lease_lost"
    assert env.run(run.run_id).state == "waiting" and tool.runs == 0
    env.decide(run.run_id, "approved")
    assert env.worker("w2").run_once() == "succeeded"
    done = env.run(run.run_id)
    assert done.state == "succeeded" and tool.runs == 1
    assert done.usage.tokens == 9
    assert [s.name for s in env.engine.list_steps(run.run_id)] == ["agent_run", "step:1", "step:2"]
