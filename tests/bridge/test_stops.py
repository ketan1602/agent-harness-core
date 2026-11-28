"""Cancel and budget: the loop stops at a step boundary and the run ends in the mapped state."""

import pytest

from harness_core.engine.models import Budget
from harness_core.engine.testkit import FakeClock, InMemoryStore

from .support import FINAL, CountingTool, Providers, Tools, make_env, reply


def test_cancel_stops_at_the_next_step_boundary():
    holder = {}
    tool = CountingTool("echo", on_run=lambda: holder["env"].engine.cancel(holder["run"].run_id))
    providers = Providers(reply("echo", {"n": 1}), reply("echo", {"n": 2}), FINAL)
    env = make_env(InMemoryStore(), FakeClock(), providers, Tools(tool))
    holder["env"], holder["run"] = env, env.start()
    assert env.worker().run_once() == "cancelled"
    run = env.run(holder["run"].run_id)
    assert (run.state, run.reason) == ("cancelled", "cancel_requested")
    assert tool.runs == 1 and providers.calls == 1  # step 1 finished, step 2 never started
    assert env.metrics.count("bridge_segments_completed_total", outcome="cancelled") == 1


def _stepper(**usage):
    return Providers(*(reply("echo", {"n": i}, **usage) for i in range(6)), FINAL)


@pytest.mark.parametrize(
    ("limit", "usage", "reason", "calls"),
    [
        (Budget(max_tokens=14), {"tokens": (5, 2)}, "budget:max_tokens", 2),
        (Budget(max_steps=3), {"tokens": (5, 2)}, "budget:max_steps", 2),
        (Budget(max_cost=0.8), {"cost": 0.4}, "budget:max_cost", 2),
    ],
)
def test_kernel_stops_at_the_budget_derived_limit(limit, usage, reason, calls):
    providers = _stepper(**usage)
    env = make_env(InMemoryStore(), FakeClock(), providers, Tools(CountingTool("echo")))
    run = env.start(budget=limit)
    env.worker().run_once()
    done = env.run(run.run_id)
    assert (done.state, done.reason) == ("failed", reason)
    assert providers.calls == calls
    assert env.metrics.count("runs_stopped_total") == 0  # the loop stopped first, not the engine
    assert env.metrics.count("bridge_segments_completed_total", outcome="failed") == 1


def test_an_exhausted_engine_budget_ends_the_run_and_the_loop_stops():
    providers = _stepper(tokens=(5, 2))
    env = make_env(InMemoryStore(), FakeClock(), providers, Tools(CountingTool("echo")))
    run = env.start(budget=Budget(max_tokens=10))  # 7 after step 1, 14 after step 2: over
    assert env.worker().run_once() == "lease_lost"
    done = env.run(run.run_id)
    assert (done.state, done.reason) == ("failed", "budget:max_tokens")
    assert providers.calls == 2 and done.usage.tokens == 14
    assert env.metrics.count("runs_stopped_total", reason="budget:max_tokens") == 1
    assert env.metrics.count("bridge_segments_completed_total", outcome="failed") == 1


def test_a_run_that_completes_on_its_last_step_is_not_failed_by_the_step_cap():
    env = make_env(
        InMemoryStore(), FakeClock(), Providers(reply("echo"), FINAL), Tools(CountingTool("echo"))
    )
    run = env.start(budget=Budget(max_steps=3))  # 2 kernel steps + the worker's own step
    assert env.worker().run_once() == "succeeded"
    assert env.run(run.run_id).state == "succeeded"
