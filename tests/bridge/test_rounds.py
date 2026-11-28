"""A model that keeps re-proposing a denied write cannot loop forever, and the loop's
repeat-detection and counters survive a park or a crash."""

import pytest

from harness_core.bridge import APPROVAL_ROUNDS_EXCEEDED, BridgeConfig, EngineApprovals
from harness_core.engine.testkit import FakeClock, InMemoryStore
from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.loop import AllowRulesPolicy
from harness_core.kernel.loop.checkpoint import restore
from harness_core.kernel.trace import InMemoryTelemetry

from .support import FINAL, CountingTool, Providers, Tools, make_env, reply
from .test_crash import FlakyPayloads, crash_worker_a, tools

ASK_PAY = AllowRulesPolicy(ask=["pay"])


def _pay():
    return CountingTool("pay", RiskTier.IRREVERSIBLE_WRITE, idempotent=False)


def _deny_until_done(env, run, limit=20):
    for _ in range(limit):
        env.worker("w").run_once()
        if env.run(run.run_id).state not in ("waiting", "queued", "running"):
            return
        if env.run(run.run_id).state == "waiting":
            env.decide(run.run_id, "denied")
    raise AssertionError("the run never ended")


def test_a_model_that_keeps_proposing_writes_ends_after_the_approval_round_limit():
    pay = _pay()
    providers = Providers(*(reply("pay", {"i": i}) for i in range(10)), FINAL)  # new args each time
    env = make_env(InMemoryStore(), FakeClock(), providers, Tools(pay), ASK_PAY, 60, max_rounds=3)
    run = env.start()
    _deny_until_done(env, run)
    done = env.run(run.run_id)
    assert (done.state, done.reason) == ("failed", APPROVAL_ROUNDS_EXCEEDED)
    assert pay.runs == 0 and providers.calls == 4  # three denied rounds, the fourth is refused
    assert env.engine.get_wait(run.run_id).wait_id.endswith(":w3")  # no fourth engine wait
    assert env.metrics.count("bridge_approval_rounds_exceeded_total") == 1
    assert env.metrics.count("bridge_approvals_waited_total") == 3
    store = env.payloads.checkpoints(run.run_id)  # the refused call: recorded, never grantable
    pending = restore(store, store.latest(run.run_id)).pending
    adapter = EngineApprovals(env.engine, store, run.run_id)
    assert adapter.status(pending.request_id).status == "denied"
    assert adapter.consume(pending.request_id, pending.call) is False


def test_identical_re_proposals_trip_the_stuck_detector_across_segments():
    pay = _pay()
    providers = Providers(reply("pay", {"invoice": 4711}))  # the same write, forever
    env = make_env(InMemoryStore(), FakeClock(), providers, Tools(pay), ASK_PAY, 60)
    run = env.start()
    _deny_until_done(env, run)
    done = env.run(run.run_id)
    assert (done.state, done.reason) == ("failed", "stuck_abort")
    assert pay.runs == 0 and providers.calls == 3  # the third identical call ends it


def test_a_grant_after_one_denial_still_executes_once():
    pay = _pay()
    providers = Providers(reply("pay", {"i": 0}), reply("pay", {"i": 1}), FINAL)
    env = make_env(InMemoryStore(), FakeClock(), providers, Tools(pay), ASK_PAY, 60)
    run = env.start()
    env.worker().run_once()
    env.decide(run.run_id, "denied")
    env.worker("w2").run_once()
    assert env.run(run.run_id).state == "waiting"
    env.decide(run.run_id, "approved")
    assert env.worker("w3").run_once() == "succeeded"
    assert pay.runs == 1 and env.run(run.run_id).state == "succeeded"


def test_repeat_detection_survives_a_crash_and_resume():
    toolset = tools("echo", idempotent=True)
    providers = Providers(reply("echo", {"n": 1}))  # three identical calls in a row abort
    env = make_env(InMemoryStore(), FakeClock(), providers, toolset)
    run = env.start()
    crash_worker_a(env, run, FlakyPayloads(env.payloads, 2))  # dies as step 2 is checkpointed
    env.worker("B").run_once()
    done = env.run(run.run_id)
    assert (done.state, done.reason) == ("failed", "stuck_abort")
    assert toolset.get("echo").runs == 2  # a fresh detector would have allowed a third run


@pytest.mark.parametrize("bad", [0, -1, True, 2.5, "3"])
def test_the_round_limit_is_validated_loudly(bad):
    with pytest.raises(ValueError, match="max_approval_rounds"):
        BridgeConfig(InMemoryTelemetry(), None, max_approval_rounds=bad)


def test_the_round_limit_defaults_to_three():
    assert BridgeConfig(InMemoryTelemetry(), None).max_approval_rounds == 3
