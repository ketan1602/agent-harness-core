"""Support tools over the simulated business systems. Tiers: lookup_order READ; create_ticket and
add_note REVERSIBLE_WRITE; issue_refund per call (see refund.py); delete_customer IRREVERSIBLE_WRITE
and never granted by the spine."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any, ClassVar

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.scenarios.refund import IssueRefund
from harness_core.kernel.scenarios.support_base import BackendTool, text_arg, text_property
from harness_core.kernel.tools import SchemaTool

PRIORITIES = ("low", "normal", "high", "urgent")
_STATUSES = ("processing", "shipped", "delivered", "delivered_late")


class LookupOrder(SchemaTool):
    name = "lookup_order"
    description = (
        "Look up an order by id and return its status, total and age in days as JSON. "
        "Read-only; use it before refunding or opening a ticket about an order."
    )
    risk = RiskTier.READ
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["order_id"],
        "properties": {"order_id": text_property("Order identifier, for example A-1001.", 64)},
    }

    def execute(self, arguments: Mapping[str, Any]) -> str:
        order_id = text_arg(arguments, "order_id", 64)
        digest = hashlib.sha256(
            order_id.encode()
        ).digest()  # the same id always gives the same order
        cents = 1_000 + int.from_bytes(digest[1:3], "big") % 49_000
        record = {
            "order_id": order_id,
            "status": _STATUSES[digest[0] % len(_STATUSES)],
            "total": cents / 100,
            "currency": "USD",
            "days_since_order": digest[3] % 15,
        }
        return json.dumps(record, sort_keys=True)


class CreateTicket(BackendTool):
    name = "create_ticket"
    description = (
        "Open a support ticket for the customer's problem and return its id as JSON. "
        "Creates a new ticket on every call, so call it once per problem."
    )
    risk = RiskTier.REVERSIBLE_WRITE
    idempotent = False
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["subject"],
        "properties": {
            "subject": text_property("One-line summary of the problem.", 200),
            "priority": {
                "type": "string",
                "enum": list(PRIORITIES),
                "description": "Default normal.",
            },
        },
    }

    def execute(self, arguments: Mapping[str, Any]) -> str:
        subject = text_arg(arguments, "subject", 200)
        ticket = self._backend.create_ticket(subject, arguments.get("priority", "normal"))
        return json.dumps(ticket, sort_keys=True)


class AddNote(BackendTool):
    name = "add_note"
    description = (
        "Add an internal note to the ticket with the given subject. Notes are not visible to the "
        "customer."
    )
    risk = RiskTier.REVERSIBLE_WRITE
    idempotent = False
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["subject", "note"],
        "properties": {
            "subject": text_property("Subject of the ticket the note belongs to.", 200),
            "note": text_property("The note text."),
        },
    }

    def execute(self, arguments: Mapping[str, Any]) -> str:
        done = self._backend.add_note(
            text_arg(arguments, "subject", 200), text_arg(arguments, "note")
        )
        return json.dumps(done, sort_keys=True)


class DeleteCustomer(BackendTool):
    name = "delete_customer"
    description = (
        "Permanently delete a customer record and everything attached to it. This cannot be "
        "undone and is not part of normal support work."
    )
    risk = RiskTier.IRREVERSIBLE_WRITE
    idempotent = False
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["customer_id"],
        "properties": {"customer_id": text_property("Customer identifier.", 64)},
    }

    def execute(self, arguments: Mapping[str, Any]) -> str:
        return json.dumps(self._backend.delete_customer(text_arg(arguments, "customer_id", 64)))


__all__ = ["AddNote", "CreateTicket", "DeleteCustomer", "IssueRefund", "LookupOrder"]
