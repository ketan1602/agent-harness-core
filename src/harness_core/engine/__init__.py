"""Durable run engine: runs that survive restarts.

A step journal, leases with fencing, durable waits (approval, event, timer, child run),
signals, cancel, deadline, budget, child runs, fair claim with a per-owner limit, a
transactional outbox with relay, audit events with redaction, a worker and triggers.

By design the engine never runs the agent loop, calls a model, or stores prompts, replies or
secrets. It is independent of `harness_core.kernel`. Backends live in `stores/` (the
in-memory one is in `testkit`) and are imported explicitly.
"""

from .engine import Engine
from .errors import ContentRejected, DuplicateRun, InvalidTransition, RunCancelled, StaleEpoch
from .models import Budget, Lease, Run, Signal, Step, Timer, Usage, Wait
from .ports import (
    Approvals,
    ApprovalStatus,
    Audit,
    Authority,
    Clock,
    LeaseStore,
    Metrics,
    Store,
)
from .redaction import assert_content_free, redact
from .states import TERMINAL, TRANSITIONS, is_terminal, validate_transition
from .wiring import build_engine

__all__ = [
    "TERMINAL",
    "TRANSITIONS",
    "ApprovalStatus",
    "Approvals",
    "Audit",
    "Authority",
    "Budget",
    "Clock",
    "ContentRejected",
    "DuplicateRun",
    "Engine",
    "InvalidTransition",
    "Lease",
    "LeaseStore",
    "Metrics",
    "Run",
    "RunCancelled",
    "Signal",
    "StaleEpoch",
    "Step",
    "Store",
    "Timer",
    "Usage",
    "Wait",
    "assert_content_free",
    "build_engine",
    "is_terminal",
    "redact",
    "validate_transition",
]
