"""IssueRefund: the argument-aware tool. The tier depends on the amount, so the kernel loop asks
for approval above the business limit and fails closed on any amount it cannot read as money."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from typing import Any, ClassVar

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.scenarios.support_base import BackendTool, text_arg, text_property
from harness_core.kernel.tools import ToolError
from harness_core.scenarios.support.support import SupportBackend


def valid_limit(limit: Any) -> bool:
    if isinstance(limit, bool) or not isinstance(limit, int | float):
        return False
    return not isinstance(limit, float) or math.isfinite(limit)


def amount_tier(amount: Any, limit: float) -> RiskTier:
    """REVERSIBLE_WRITE at or below the limit; everything else, including junk, is irreversible."""
    if isinstance(amount, bool) or not isinstance(amount, int | float):
        return RiskTier.IRREVERSIBLE_WRITE
    if isinstance(amount, float) and not math.isfinite(amount):
        return RiskTier.IRREVERSIBLE_WRITE
    if amount < 0 or amount > limit:
        return RiskTier.IRREVERSIBLE_WRITE
    return RiskTier.REVERSIBLE_WRITE


class IssueRefund(BackendTool):
    name = "issue_refund"
    risk = RiskTier.REVERSIBLE_WRITE  # static floor; the per-call tier comes from risk_for
    idempotent = False
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["order_id", "amount"],
        "properties": {
            "order_id": text_property("Identifier of the order to refund, for example A-1001.", 64),
            "amount": {
                "type": "number",
                "minimum": 0,
                "description": "Refund amount in the order currency, greater than zero.",
            },
        },
    }

    def __init__(self, backend: SupportBackend, refund_limit: float, **kw: Any) -> None:
        if not valid_limit(refund_limit) or refund_limit < 0:
            raise ValueError("refund_limit must be a finite number >= 0")
        super().__init__(backend, **kw)
        self._limit = refund_limit
        self.description = (
            "Refund an order, in full or in part. Refunds up to "
            f"{refund_limit:g} run immediately; larger refunds pause the run until a "
            "supervisor approves that exact refund. Look the order up first."
        )

    @property
    def refund_limit(self) -> float:
        return self._limit

    def risk_for(self, arguments: Mapping[str, Any]) -> RiskTier:
        return amount_tier(arguments.get("amount"), self._limit)

    def execute(self, arguments: Mapping[str, Any]) -> str:
        order_id, amount = text_arg(arguments, "order_id", 64), arguments["amount"]
        if amount_tier(amount, math.inf) is RiskTier.IRREVERSIBLE_WRITE or amount <= 0:
            raise ToolError("argument 'amount' must be a finite number greater than zero")
        return json.dumps(self._backend.issue_refund(order_id, amount), sort_keys=True)
