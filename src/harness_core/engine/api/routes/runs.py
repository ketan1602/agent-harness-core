"""Runs: start (idempotent on owner+dedupe_key), get, list, cancel, signal, invocation.

Route order matters: fixed paths are declared before the parameterised `/{run_id}` ones.
"""

import re
import uuid
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from harness_core.engine.models import Budget
from harness_core.logger import get_logger

from ..guard import content_free_body
from ..invocation import InvocationResponse, Status
from ..schemas import SignalBody, StartRun

log = get_logger(__name__)
router = APIRouter(prefix="/api/v1/runs", dependencies=[Depends(content_free_body)])
_CORRELATION = re.compile(r"[A-Za-z0-9._:\-]{1,128}")
_OUTCOMES = {
    ("succeeded", ""): Status.SUCCEEDED_VERIFIED,
    ("failed", "needs_human"): Status.FAILED_NEEDS_HUMAN,
}


def _engine(request: Request):
    return request.app.state.engine


def _run_or_404(engine, run_id: str):
    try:
        return engine.get_run(run_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="unknown run") from exc


def _correlation_id(request: Request, body_value: str | None) -> str:
    value = body_value or request.headers.get("x-correlation-id") or str(uuid.uuid4())
    if not _CORRELATION.fullmatch(value):
        raise HTTPException(status_code=422, detail="invalid X-Correlation-ID")
    return value


@router.post("")
def start_run(body: StartRun, request: Request, response: Response):
    budget = Budget(**body.budget.model_dump()) if body.budget else None
    run = _engine(request).start_run(
        body.owner,
        body.actor,
        body.workflow_hash,
        budget,
        body.deadline_s,
        body.dedupe_key,
        caller=request.state.principal.subject,
        correlation_id=_correlation_id(request, body.correlation_id),
    )
    if run.correlation_id:
        response.headers["X-Correlation-ID"] = run.correlation_id
    return asdict(run)


@router.get("")
def list_runs(request: Request, owner: str | None = None, state: str | None = None):
    return [asdict(r) for r in _engine(request).list_runs(owner, state)]


@router.get("/{run_id}")
def get_run(run_id: str, request: Request):
    engine = _engine(request)
    run = _run_or_404(engine, run_id)
    return {"run": asdict(run), "steps": [asdict(s) for s in engine.list_steps(run_id)]}


@router.post("/{run_id}/cancel")
def cancel(run_id: str, request: Request):
    engine = _engine(request)
    _run_or_404(engine, run_id)
    engine.cancel(run_id)
    return asdict(engine.get_run(run_id))


@router.post("/{run_id}/signal")
def signal(run_id: str, body: SignalBody, request: Request):
    engine = _engine(request)
    _run_or_404(engine, run_id)
    engine.signal(run_id, body.name, body.signal_id, body.payload_ref)
    return {"run_id": run_id, "signal_id": body.signal_id}


@router.get("/{run_id}/invocation")
def invocation(run_id: str, request: Request):
    """The run's outcome as an invocation response. Mapping: succeeded becomes
    succeeded_verified, with the completed steps' result hashes as evidence; failed with reason
    needs_human becomes failed_needs_human. Any other state is 409. An invalid response is 502."""
    engine = _engine(request)
    run = _run_or_404(engine, run_id)
    status = _OUTCOMES.get((run.state, run.reason if run.state == "failed" else ""))
    if status is None:
        raise HTTPException(status_code=409, detail="run has no invocation outcome yet")
    steps = engine.list_steps(run_id)
    evidence = tuple(s.result_hash for s in steps if s.state == "completed" and s.result_hash)
    try:
        response = InvocationResponse(
            run_id=run_id,
            status=status,
            evidence=evidence,
            trace_ref=run.trace_id,
            correlation_id=run.correlation_id,
            caller=run.caller,
        )
    except ValueError as exc:
        log.error(
            "invalid_invocation_response",
            trace_id=run_id,
            span_id=run_id,
            correlation_id=run.correlation_id,
            status=status.value,
        )
        detail = "invalid invocation response rejected: succeeded_verified requires evidence"
        raise HTTPException(status_code=502, detail=detail) from exc
    return response.model_dump(mode="json")
