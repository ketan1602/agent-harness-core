"""Redaction guard for request bodies: content-like fields and secret-looking values are 422."""

from fastapi import HTTPException, Request

from harness_core.engine.errors import ContentRejected
from harness_core.engine.redaction import assert_content_free


async def content_free_body(request: Request) -> None:
    try:
        body = await request.json()
    except ValueError:
        return  # body validation reports malformed JSON
    try:
        assert_content_free(body, "body")
    except ContentRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
