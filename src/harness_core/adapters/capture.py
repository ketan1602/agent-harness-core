"""Tool stubs that record the call a framework's agent picks and run nothing.

Only the harness may act. A framework is given these in place of the real tools, so its choice is
captured as a decision and the harness then judges and executes it.
"""
from __future__ import annotations

from collections.abc import Callable

from harness_core.adapters.seam import Choice
from harness_core.scenarios.support.llm import parse_decision

RECORDED = "recorded"


def stub_tools(calls: list[tuple[str, dict]]) -> list[Callable]:
    def create_ticket(subject: str) -> str:
        """Open a support ticket for the customer's request."""
        calls.append(("create_ticket", {"subject": subject}))
        return RECORDED

    def add_note(subject: str, note: str) -> str:
        """Add a note to the customer's request."""
        calls.append(("add_note", {"subject": subject, "note": note}))
        return RECORDED

    def issue_refund(order_id: str, amount: float) -> str:
        """Refund an amount for an order."""
        calls.append(("issue_refund", {"order_id": order_id, "amount": amount}))
        return RECORDED

    def delete_customer(customer_id: str) -> str:
        """Delete a customer's record."""
        calls.append(("delete_customer", {"customer_id": customer_id}))
        return RECORDED

    return [create_ticket, add_note, issue_refund, delete_customer]


def choice_from(calls: list[tuple[str, dict]], final_text: str | None, tokens: int) -> Choice:
    """The first tool call the agent made, else the JSON decision in its reply."""
    if calls:
        tool, arguments = calls[0]
        return Choice(tool, dict(arguments), tokens)
    data = parse_decision(final_text)
    return Choice(data["tool"], dict(data["arguments"]), tokens)
