"""Crash and fencing: a second worker continues from the last checkpoint, a stale one is stopped."""

import pytest

from harness_core.bridge import BridgeActivity, BridgeConfig
from harness_core.engine.errors import StaleEpoch
from harness_core.engine.testkit import FakeClock, InMemoryStore, SimulatedCrash
from harness_core.engine.worker import StepContext
from harness_core.kernel.contracts import RiskTier

from .support import FINAL, OWNER, CountingTool, Providers, Tools, make_env, reply


class CrashingStore:
    """Dies (SimulatedCrash) just before the n-th state checkpoint is persisted."""

    def __init__(self, inner, n):
        self._inner, self._left = inner, n

    def put(self, key, payload):
        if "/state/" in key:
            self._left -= 1
            if self._left == 0:
                raise SimulatedCrash(key)
        self._inner.put(key, payload)

    def get(self, key):
        return self._inner.get(key)

    def latest(self, run_id):
        return self._inner.latest(run_id)


class FlakyPayloads:
    def __init__(self, inner, crash_on_state_put):
        self._inner, self._n = inner, crash_on_state_put

    def task(self, run_id):
        return self._inner.task(run_id)

    def capabilities(self, run_id):
        return self._inner.capabilities(run_id)

    def checkpoints(self, run_id):
        return CrashingStore(self._inner.checkpoints(run_id), self._n)


def crash_worker_a(env, run, payloads):
    """Worker A claims the run, starts the activity and dies mid-way: nothing is finished."""
    lease = env.engine.claim("A")
    key = f"{run.run_id}:agent_run"
    step = env.engine.begin_step(run.run_id, lease.epoch, "agent_run", key, True)
    ctx = StepContext(run.run_id, OWNER, run.actor, lease.epoch, step.attempt, key)
    activity = BridgeActivity(env.engine, payloads, BridgeConfig(env.telemetry, None))
    with pytest.raises(SimulatedCrash):
        activity(ctx)
    env.clock.advance(31)  # past the lease ttl
    env.engine.tick()
    assert env.run(run.run_id).state == "queued"


def tools(*names, idempotent=False):
    return Tools(*(CountingTool(n, RiskTier.REVERSIBLE_WRITE, idempotent) for n in names))


def test_crash_before_the_first_checkpoint_replays_without_a_duplicate_side_effect():
    toolset = tools("charge")
    env = make_env(InMemoryStore(), FakeClock(), Providers(reply("charge"), FINAL), toolset)
    run = env.start()
    crash_worker_a(env, run, FlakyPayloads(env.payloads, 1))  # tool ran, state never saved
    assert env.payloads.checkpoints(run.run_id).latest(run.run_id) is None
    assert toolset.get("charge").runs == 1
    assert env.worker("B").run_once() == "succeeded"
    assert toolset.get("charge").runs == 1  # the journalled result was reused


def test_crash_after_a_checkpoint_resumes_from_it_and_never_repeats_a_completed_call():
    toolset = tools("first", "second")
    providers = Providers(reply("first"), reply("second"), FINAL)
    env = make_env(InMemoryStore(), FakeClock(), providers, toolset)
    run = env.start()
    crash_worker_a(env, run, FlakyPayloads(env.payloads, 2))  # dies as step 2 is checkpointed
    assert env.worker("B").run_once() == "succeeded"
    assert [toolset.get(n).runs for n in ("first", "second")] == [1, 1]
    steps = {s.name: s for s in env.engine.list_steps(run.run_id)}
    assert steps["step:1"].attempt == 1 and steps["step:2"].attempt == 2
    assert all(s.state == "completed" for s in steps.values())
    assert env.metrics.count("bridge_crash_resumes_total") == 1
    assert env.run(run.run_id).usage.tokens == 7 + 7 + 2  # counted once, not again on replay


def test_a_non_idempotent_call_in_doubt_is_left_to_a_human():
    def die():
        raise SimulatedCrash("inside the tool")

    toolset = Tools(CountingTool("wire", RiskTier.REVERSIBLE_WRITE, False, on_run=die))
    env = make_env(InMemoryStore(), FakeClock(), Providers(reply("wire"), FINAL), toolset)
    run = env.start()
    crash_worker_a(env, run, env.payloads)
    assert env.worker("B").run_once() == "lease_lost"
    done = env.run(run.run_id)
    assert (done.state, done.reason) == ("failed", "needs_human")
    assert toolset.get("wire").runs == 1  # never run a second time


def test_a_stale_worker_cannot_commit_anything():
    toolset, state = tools("echo", idempotent=True), {}

    def lose_lease_on_second_call(provider):
        if provider.calls == 1:  # the call about to be made is the second one
            env = state["env"]
            env.clock.advance(31)
            env.engine.tick()
            state["lease_b"] = env.engine.claim("B")

    providers = Providers(
        reply("echo", {"n": 1}), reply("echo", {"n": 2}), FINAL, hook=lose_lease_on_second_call
    )
    env = make_env(InMemoryStore(), FakeClock(), providers, toolset)
    state["env"], run = env, env.start()
    lease = env.engine.claim("A")
    key = f"{run.run_id}:agent_run"
    step = env.engine.begin_step(run.run_id, lease.epoch, "agent_run", key, True)
    ctx = StepContext(run.run_id, OWNER, run.actor, lease.epoch, step.attempt, key)
    store = env.payloads.checkpoints(run.run_id)
    with pytest.raises(StaleEpoch):  # the bridge does not swallow it
        env.activity(ctx)
    assert state["lease_b"].epoch > lease.epoch
    assert toolset.get("echo").runs == 1  # step 2's tool never started
    assert store.latest(run.run_id) == f"{run.run_id}/state/1003"  # step 1 only, nothing later
    assert [s.name for s in env.engine.list_steps(run.run_id)] == ["agent_run", "step:1"]
    assert env.metrics.count("bridge_segments_failed_total", error_type="StaleEpoch") == 1


def test_a_stale_worker_does_not_even_call_the_model():
    providers = Providers(reply("echo"), FINAL)
    env = make_env(InMemoryStore(), FakeClock(), providers, tools("echo", idempotent=True))
    run = env.start()
    stale = env.engine.claim("A")
    env.clock.advance(31)
    env.engine.tick()
    env.engine.claim("B")
    ctx = StepContext(run.run_id, OWNER, run.actor, stale.epoch, 1, "k")
    with pytest.raises(StaleEpoch):
        env.activity(ctx)
    assert providers.calls == 0
    assert env.payloads.checkpoints(run.run_id).latest(run.run_id) is None
