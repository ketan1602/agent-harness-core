"""Kernel to durable-engine bridge: the kernel's agent loop as a durable engine activity.

The only package that imports both `harness_core.kernel` and `harness_core.engine`; neither of
them imports it. A run can wait hours for a human approval, survive a worker crash, honour
cancel and budget, and resume where it stopped. The engine journal receives only ids, hashes,
counts, statuses and usage; the task, tools, policy and checkpoints stay behind `RunPayloads`.
"""

from .approvals import EngineApprovals
from .config import BridgeConfig
from .errors import EngineStopped, ToolInDoubt
from .handler import BridgeActivity, register_agent_activity
from .limits import limits_from_budget
from .metrics import BridgeMetrics
from .outcomes import (
    APPROVAL_ROUNDS_EXCEEDED,
    OUTCOMES,
    UNMAPPED,
    Outcome,
    outcome_for,
    summary_ref,
)
from .payloads import Capabilities, RunPayloads
from .payloads_dir import DirectoryPayloads
from .payloads_memory import InMemoryPayloads

__all__ = [
    "APPROVAL_ROUNDS_EXCEEDED",
    "OUTCOMES",
    "UNMAPPED",
    "BridgeActivity",
    "BridgeConfig",
    "BridgeMetrics",
    "Capabilities",
    "DirectoryPayloads",
    "EngineApprovals",
    "EngineStopped",
    "InMemoryPayloads",
    "Outcome",
    "RunPayloads",
    "ToolInDoubt",
    "limits_from_budget",
    "outcome_for",
    "register_agent_activity",
    "summary_ref",
]
