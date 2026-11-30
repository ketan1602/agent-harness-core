"""Support tools: schemas, validation, failure modes, backend effects."""

import json

import pytest

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.scenarios import (
    AddNote,
    CreateTicket,
    DeleteCustomer,
    IssueRefund,
    LookupOrder,
)
from harness_core.scenarios.support.support import SupportBackend


def tools(backend):
    return [LookupOrder(), CreateTicket(backend), AddNote(backend), IssueRefund(backend, 100),
            DeleteCustomer(backend)]  # fmt: skip


def test_every_schema_is_strict_and_every_required_field_is_declared():
    for tool in tools(SupportBackend()):
        schema = tool.parameters
        assert schema["type"] == "object" and schema["additionalProperties"] is False
        assert set(schema["required"]) <= set(schema["properties"])
        assert len(tool.description) > 30
        assert tool.spec()["function"]["name"] == tool.name


def test_tiers_and_names():
    t = {x.name: x for x in tools(SupportBackend())}
    assert set(t) == {
        "lookup_order",
        "create_ticket",
        "add_note",
        "issue_refund",
        "delete_customer",
    }
    assert t["lookup_order"].risk is RiskTier.READ
    assert t["create_ticket"].risk is RiskTier.REVERSIBLE_WRITE
    assert t["add_note"].risk is RiskTier.REVERSIBLE_WRITE
    assert t["delete_customer"].risk is RiskTier.IRREVERSIBLE_WRITE
    assert not t["create_ticket"].idempotent and t["lookup_order"].idempotent


@pytest.mark.parametrize(
    ("make", "args", "message"),
    [
        (lambda b: LookupOrder(), {}, "missing required argument 'order_id'"),
        (lambda b: LookupOrder(), {"order_id": 7}, "must be of type string"),
        (lambda b: LookupOrder(), {"order_id": "A", "x": 1}, "unexpected argument 'x'"),
        (lambda b: CreateTicket(b), {"subject": "s", "priority": "asap"}, "must be one of"),
        (lambda b: CreateTicket(b), {}, "missing required argument 'subject'"),
        (lambda b: AddNote(b), {"subject": "s"}, "missing required argument 'note'"),
        (lambda b: DeleteCustomer(b), {"customer_id": None}, "must be of type string"),
    ],
)
def test_schema_violations_are_error_results_and_cause_no_effect(make, args, message):
    backend = SupportBackend()
    res = make(backend).run(args)
    assert res.failed and message in res.error and backend.effects == []


@pytest.mark.parametrize("value", ["", "   ", "x" * 5000])
def test_blank_or_oversized_text_is_refused_without_effect(value):
    backend = SupportBackend()
    assert CreateTicket(backend).run({"subject": value}).failed
    assert AddNote(backend).run({"subject": "s", "note": value}).failed
    assert LookupOrder().run({"order_id": value}).failed
    assert backend.effects == []


def test_lookup_order_is_deterministic_and_has_no_effect():
    first = json.loads(LookupOrder().run({"order_id": "A-1001"}).content)
    again = json.loads(LookupOrder().run({"order_id": "A-1001"}).content)
    other = json.loads(LookupOrder().run({"order_id": "A-1002"}).content)
    assert first == again and first["order_id"] == "A-1001" and first != other
    assert set(first) == {"order_id", "status", "total", "currency", "days_since_order"}


def test_create_ticket_records_one_effect_and_returns_its_id():
    backend = SupportBackend()
    res = CreateTicket(backend).run({"subject": " late parcel ", "priority": "high"})
    assert json.loads(res.content) == {"id": "T-1", "subject": "late parcel"}
    assert backend.effects == [{"tool": "create_ticket", "subject": "late parcel"}]


def test_add_note_and_delete_customer_record_effects():
    backend = SupportBackend()
    AddNote(backend).run({"subject": "late parcel", "note": "called customer"})
    DeleteCustomer(backend).run({"customer_id": "C-9"})
    assert [e["tool"] for e in backend.effects] == ["add_note", "delete_customer"]


def test_backend_failure_is_an_error_result_not_a_crash_at_the_executor():
    backend = SupportBackend(fail_times=1)
    with pytest.raises(Exception, match="unreachable"):
        CreateTicket(backend).run({"subject": "s"})  # the loop's executor turns this into a result
    assert backend.effects == []
