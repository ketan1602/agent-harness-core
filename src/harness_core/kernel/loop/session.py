"""Session helpers over a CheckpointStore: find the latest checkpoint of a run, and fork a run into an independent history."""

from __future__ import annotations

import copy

from harness_core.kernel.protocols import CheckpointStore


def fork_run(store: CheckpointStore, ref: str, new_run_id: str) -> str:
    """Copy the checkpoint at `ref` under `new_run_id`; the fork then continues via AgentLoop.resume_from(returned ref).
    Refused while the run awaits approval: a grant is single-use and bound to the original request, so a fork must not share it."""
    state = copy.deepcopy(store.get(ref))
    if state["pending"] is not None:
        raise ValueError("cannot fork a run awaiting approval; decide it first")
    n = ref.rsplit("/", 1)[1]
    msgs_ref = f"{new_run_id}/messages/{n}"
    store.put(msgs_ref, copy.deepcopy(store.get(state["messages_ref"])))
    new_ref = f"{new_run_id}/state/{n}"
    store.put(new_ref, {**state, "run_id": new_run_id, "messages_ref": msgs_ref})
    return new_ref
