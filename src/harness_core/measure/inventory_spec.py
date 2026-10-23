"""Static maps for the embedded-state inventory: the run-record fields still compared as a legacy
cross-check, and the six governance-chain items the article names. What each capability holds is
not stated here: it is read back from the harness (see scenarios/support/state_snapshot.py)."""
from __future__ import annotations

LEGACY_FIELDS: dict[str, list[str]] = {
    "execution": ["attempts", "status"],
    "knowledge": ["status", "effects"],
    "context": ["interventions"],
    "memory": ["effects"],
    "tools": ["effects", "status", "reason"],
    "orchestration": ["human", "status"],
    "governance": ["status", "reason"],
    "observability": ["events"],
    "evaluation": ["verdict"],
    "learning": [],
}

ITEMS: list[dict] = [
    {"item": "Governance", "capabilities": ["governance"],
     "note": "Authority, budget and approver rules live in the harness, not the framework."},
    {"item": "Observability", "capabilities": ["observability"],
     "note": "The event trail is written by the harness for every run."},
    {"item": "Security", "capabilities": ["tools", "context", "governance"],
     "note": "Tool grants, context stripping and authority checks are harness state."},
    {"item": "Knowledge access", "capabilities": ["knowledge", "context"],
     "note": "Retrieval and what the model may see are decided by the harness."},
    {"item": "Human approval chains", "capabilities": ["governance", "orchestration"],
     "note": "Paused runs and approver checks are harness state."},
    {"item": "Deployment", "capabilities": [],
     "note": "Not one of the ten capability types: it belongs to the Prepare phase of the loop, "
             "outside the model."},
]

IGNORED_KEYS = frozenset({"run_id", "trace_id", "span_id", "seconds", "model_seconds", "timestamp", "ts"})
