"""Nothing the bridge writes to the engine, its audit relay, its counters or its logs holds content."""

import json

import structlog

from harness_core.engine import assert_content_free

TASK = "settle invoice 4711 for Contoso"
TOOL_OUTPUT = "pay ok"


def _full_flow(env):
    run = env.start(task=TASK)
    env.worker().run_once()
    env.decide(run.run_id, "approved")
    env.worker("w2").run_once()
    env.engine.tick()  # relays the outbox to the audit sink
    return run


def test_the_engine_journal_and_audit_events_are_content_free(approval_env):
    run = _full_flow(approval_env)
    assert approval_env.run(run.run_id).state == "succeeded"
    records = approval_env.store.dump()
    assert_content_free(records)
    assert_content_free(approval_env.audit.events)
    assert approval_env.audit.events  # the scan is not vacuous
    text = json.dumps(records, default=str) + json.dumps(approval_env.audit.events, default=str)
    assert TASK not in text and TOOL_OUTPUT not in text and "4711" not in text
    refs = [s.result_ref for s in approval_env.engine.list_steps(run.run_id)]
    assert f"{run.run_id}/state/1002" in refs  # ids and keys only, here the pending checkpoint


def test_the_content_stays_application_side(approval_env):
    run = _full_flow(approval_env)
    store = approval_env.payloads.checkpoints(run.run_id)
    messages = store.get(store.get(store.latest(run.run_id))["messages_ref"])["messages"]
    assert messages[0]["content"] == TASK
    assert approval_env.payloads.task(run.run_id) == TASK


def test_logs_carry_ids_and_codes_never_content(approval_env):
    with structlog.testing.capture_logs() as events:
        _full_flow(approval_env)
    names = {e["event"] for e in events}
    assert {"segment_started", "approval_wait", "segment_completed"} <= names
    assert TASK not in str(events) and TOOL_OUTPUT not in str(events) and "4711" not in str(events)
    bridge = [e for e in events if e["event"].startswith(("segment_", "approval_wait"))]
    assert all("trace_id" in e for e in bridge)


def test_counters_for_segments_and_approvals(approval_env):
    _full_flow(approval_env)
    m = approval_env.metrics
    assert m.count("bridge_segments_started_total") == 2
    assert m.count("bridge_segments_completed_total", outcome="succeeded") == 1
    assert m.count("bridge_approvals_waited_total") == 1
    assert m.count("bridge_approvals_resumed_total", outcome="granted") == 1
    assert m.count("bridge_segments_failed_total") == 0
