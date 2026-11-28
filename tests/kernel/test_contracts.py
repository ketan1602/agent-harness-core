import pytest
from pydantic import ValidationError

from harness_core.kernel.contracts import (
    InvocationResponse,
    InvocationStatus,
    ToolResult,
    TraceEvent,
    export,
    json_schemas,
)


def test_empty_result_is_valid_and_failure_is_distinct():
    ok = ToolResult(call_id="1", status="ok")
    assert ok.content == "" and not ok.failed
    assert ToolResult(call_id="1", status="error", error="boom").failed
    with pytest.raises(ValidationError):
        ToolResult(call_id="1", status="error")
    with pytest.raises(ValidationError):
        ToolResult(call_id="1", status="ok", error="x")


def test_verified_success_needs_evidence():
    with pytest.raises(ValidationError):
        InvocationResponse(run_id="r", status=InvocationStatus.SUCCEEDED_VERIFIED)
    with pytest.raises(ValidationError):
        InvocationResponse(run_id="r", status="succeeded_verified", evidence=("  ",))
    assert InvocationResponse(
        run_id="r", status="succeeded_verified", evidence=("tests passed",)
    ).evidence
    assert (
        InvocationResponse(run_id="r", status="denied_by_policy").status
        is InvocationStatus.DENIED_BY_POLICY
    )


def test_trace_event_rejects_content():
    assert (
        TraceEvent(run_id="r", seq=0, ts=1.0, kind="step", fields={"tool": "x"}).schema_version == 1
    )
    with pytest.raises(ValidationError):
        TraceEvent(run_id="r", seq=0, ts=1.0, kind="step", fields={"Prompt": "secret"})
    with pytest.raises(ValidationError):
        TraceEvent(run_id="r", seq=0, ts=1.0, kind="step", prompt="x")


def test_schema_export(tmp_path):
    assert set(json_schemas()) == {
        "ToolCall",
        "ToolResult",
        "TraceEvent",
        "InvocationRequest",
        "InvocationResponse",
    }
    assert len(export(tmp_path)) == 5
