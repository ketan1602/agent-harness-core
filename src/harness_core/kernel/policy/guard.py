"""Guard decision: hardline forces deny, a dangerous hit forces at least ask. Used by TierPolicy so
any consumer of the policy sees the same answer the executor enforces."""

from __future__ import annotations

from typing import Any

from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.policy.danger import Dangerous
from harness_core.kernel.policy.hardline import Hardline
from harness_core.kernel.protocols import Decision


def apply_guards(
    call: ToolCall,
    decision: Decision,
    hardline: Hardline,
    dangerous: Dangerous,
    tool: Any | None = None,
) -> Decision:
    if hardline.check(call, tool) is not None:
        return "deny"
    if decision == "allow" and dangerous.check(call, tool) is not None:
        return "ask"
    return decision
