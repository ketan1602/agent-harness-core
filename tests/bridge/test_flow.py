"""Run without approval, and the durable approval round trip: grant, deny, expire."""

from harness_core.engine.testkit import FakeClock, InMemoryStore
from harness_core.kernel.contracts import RiskTier

from .support import FINAL, ByStepProvider, CountingTool, Tools, make_env, reply

# The worker reports "lease_lost" for a run the activity parked or finished itself (the engine
# Runner has no 'settled by the activity' outcome); the run state is what these tests assert.


def test_completes_without_approval(simple_env):
    env, run = simple_env, simple_env.start()
    assert env.worker().run_once() == "succeeded"
    done = env.run(run.run_id)
    assert (done.state, done.reason) == ("succeeded", "")
    assert [s.name for s in env.engine.list_steps(run.run_id)] == ["agent_run", "step:1", "step:2"]
    assert all(s.state == "completed" for s in env.engine.list_steps(run.run_id))
    assert done.usage.tokens == 9 and done.usage.steps == 3  # 7 + 2 tokens; 2 kernel + 1 worker
    assert env.tool.runs == 1 and env.worker("w2").run_once() is None


def test_approval_granted_resumes_and_executes_exactly_once(approval_env, pay_tool):
    env, run = approval_env, approval_env.start()
    assert env.worker().run_once() == "lease_lost"
    waiting = env.run(run.run_id)
    wait = env.engine.get_wait(run.run_id)
    assert waiting.state == "waiting" and pay_tool.runs == 0
    assert (wait.kind, wait.state, wait.policy) == ("approval", "pending", "continue_with_default")
    assert wait.target.startswith("apr-")
    assert env.worker("w2").run_once() is None  # nothing claimable while it waits
    env.decide(run.run_id, "approved")
    assert env.run(run.run_id).state == "queued"
    assert env.worker("w2").run_once() == "succeeded"
    assert env.run(run.run_id).state == "succeeded" and pay_tool.runs == 1
    assert env.worker("w3").run_once() is None and pay_tool.runs == 1
    assert env.engine.get_run(run.run_id).epoch == 2  # one claim before the wait, one after


def test_approval_denied_fails_the_call_and_the_run_goes_on(approval_env, pay_tool):
    env, run = approval_env, approval_env.start()
    env.worker().run_once()
    env.decide(run.run_id, "denied")
    assert env.worker("w2").run_once() == "succeeded"
    saved = env.payloads.checkpoints(run.run_id)
    messages = saved.get(saved.get(saved.latest(run.run_id))["messages_ref"])["messages"]
    assert any(m.get("content") == "denied by approver" for m in messages)
    assert pay_tool.runs == 0 and env.run(run.run_id).state == "succeeded"


def test_approval_expired_never_executes_and_ends_expired(approval_env, pay_tool):
    env, run = approval_env, approval_env.start()
    env.worker().run_once()
    env.clock.advance(61)  # past approval_timeout_s=60
    env.engine.tick()
    assert env.engine.get_wait(run.run_id).state == "timed_out"
    assert env.worker("w2").run_once() == "lease_lost"
    final = env.run(run.run_id)
    assert (final.state, final.reason) == ("expired", "approval_expired")
    assert pay_tool.runs == 0


def test_self_approval_is_refused_by_the_engine(approval_env, pay_tool):
    env, run = approval_env, approval_env.start(actor="agent-1")
    env.worker().run_once()
    env.decide(run.run_id, "approved", approver="agent-1")
    final = env.run(run.run_id)
    assert (final.state, final.reason) == ("failed", "approver_is_actor")
    assert env.worker("w2").run_once() is None and pay_tool.runs == 0


def test_a_decision_made_before_the_wait_opens_is_used_at_once():
    tool = CountingTool("pay", RiskTier.IRREVERSIBLE_WRITE)
    env = make_env(
        InMemoryStore(),
        FakeClock(),
        lambda: ByStepProvider(reply("pay"), FINAL),
        Tools(tool),
        timeout_s=None,
    )
    env.approvals._script.append(("approved", "approver-1"))  # decided as soon as it is asked
    run = env.start()
    assert env.worker().run_once() == "succeeded"
    assert tool.runs == 1 and env.run(run.run_id).state == "succeeded"
