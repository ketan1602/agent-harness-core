import hashlib

from harness_core.engine.testkit import SimulatedCrash

LEASE_TTL = 30


def start(engine, **kw):
    kw.setdefault("owner", "owner-1")
    kw.setdefault("actor", "agent-1")
    kw.setdefault("workflow_hash", "wf-hash-1")
    return engine.start_run(**kw)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def do_step(engine, lease, name, executed, idempotent=True, **usage):
    """Worker-side step: begin, execute once if not already completed, complete."""
    step = engine.begin_step(lease.run_id, lease.epoch, name, f"{lease.run_id}:{name}", idempotent)
    if step.state == "completed":
        return step
    executed.append((name, step.idempotency_key))
    ref = f"blob://{name}"
    return engine.complete_step(lease.run_id, lease.epoch, step.seq, ref, sha(ref), **usage)


def drive(engine, worker_id, executed, names=("s1", "s2"), idempotent=True):
    """Claim a run and run all steps then finish. Returns the run id or None if nothing claimed."""
    lease = engine.claim(worker_id)
    if lease is None:
        return None
    for name in names:
        do_step(engine, lease, name, executed, idempotent)
    engine.finish(lease.run_id, lease.epoch, "succeeded")
    return lease.run_id


def crash_and_recover(engine, env, worker_id, executed, **kw):
    """Run a worker until it crashes, then let its lease expire and reclaim the run."""
    try:
        drive(engine, worker_id, executed, **kw)
    except SimulatedCrash:
        pass
    else:
        raise AssertionError("expected a crash")
    env["clock"].advance(LEASE_TTL + 1)
    engine.tick()
