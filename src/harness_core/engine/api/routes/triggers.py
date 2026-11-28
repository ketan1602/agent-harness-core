"""POST /api/v1/triggers/{name}: deliver an event to a configured event trigger."""

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request

from ..guard import content_free_body

router = APIRouter(prefix="/api/v1/triggers", dependencies=[Depends(content_free_body)])


@router.post("/{name}")
def deliver(name: str, request: Request, payload: dict):
    trigger = request.app.state.triggers.get(name)
    if trigger is None:
        raise HTTPException(status_code=404, detail="unknown trigger")
    caller = request.state.principal.subject
    try:
        runs = trigger.fire(request.app.state.engine, payload=payload, caller=caller)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return [asdict(r) for r in runs]
