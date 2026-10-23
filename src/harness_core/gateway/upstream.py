"""The one client that talks to the real endpoint, under the official OpenAI client's identity."""
from __future__ import annotations

import inspect
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import httpx
import openai
from openai import AsyncOpenAI

_KNOWN = set(inspect.signature(AsyncOpenAI(api_key="x").chat.completions.create).parameters) - {"extra_body"}


class UpstreamUnreachable(Exception):
    """The upstream could not be reached (connection failure or timeout)."""


@dataclass
class UpstreamResult:
    status: int
    body: dict
    chunks: AsyncIterator[dict] | None = field(default=None, repr=False)


def _error_body(exc: openai.APIStatusError) -> dict:
    try:
        return exc.response.json()
    except ValueError:
        return {"error": {"message": "upstream error", "type": "upstream_error", "code": str(exc.status_code)}}


def _split(body: dict) -> dict:
    known = {k: v for k, v in body.items() if k in _KNOWN}
    extra = {k: v for k, v in body.items() if k not in _KNOWN}
    return {**known, **({"extra_body": extra} if extra else {})}


class Upstream:
    def __init__(self, base_url: str, api_key: str, timeout: float = 120.0) -> None:
        self._client = AsyncOpenAI(base_url=base_url, api_key=api_key, max_retries=0, timeout=timeout)

    @property
    def user_agent(self) -> str:
        return self._client.user_agent

    async def chat(self, body: dict) -> UpstreamResult:
        try:
            done = await self._client.chat.completions.create(**_split({**body, "stream": False}))
            return UpstreamResult(200, done.model_dump(mode="json"))
        except openai.APIStatusError as exc:
            return UpstreamResult(exc.status_code, _error_body(exc))
        except (openai.APIConnectionError, httpx.HTTPError) as exc:
            raise UpstreamUnreachable(type(exc).__name__) from exc

    async def chat_stream(self, body: dict) -> UpstreamResult:
        """Open the stream; a non-2xx answer comes back as a result with no chunks."""
        try:
            stream = await self._client.chat.completions.create(**_split({**body, "stream": True}))
        except openai.APIStatusError as exc:
            return UpstreamResult(exc.status_code, _error_body(exc))
        except (openai.APIConnectionError, httpx.HTTPError) as exc:
            raise UpstreamUnreachable(type(exc).__name__) from exc

        async def chunks() -> AsyncIterator[dict]:
            try:
                async for chunk in stream:
                    yield chunk.model_dump(mode="json")
            except (openai.APIError, httpx.HTTPError) as exc:
                raise UpstreamUnreachable(type(exc).__name__) from exc

        return UpstreamResult(200, {}, chunks())
