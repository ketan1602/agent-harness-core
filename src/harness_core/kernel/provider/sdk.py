"""A Transport on the official `openai` SDK, for endpoints that accept only that client.

The package imports without `openai`; asking for this transport without it is a ConfigError.
SDK-level retries are off (RetryPolicy owns retrying). Errors map to the shared kinds and never
carry response bodies, keys or prompts.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from harness_core.kernel.provider.errors import (
    MALFORMED,
    TIMEOUT,
    UNREACHABLE,
    ConfigError,
    ProviderError,
    classify,
)
from harness_core.kernel.provider.transport import Transport


def _import_openai() -> Any:
    try:
        import openai
    except ImportError as exc:
        raise ConfigError(
            "LLM_TRANSPORT=openai needs the `openai` package: install openai"
        ) from exc
    return openai


def _json_or_none(response: Any) -> Any:
    try:
        return response.json()
    except ValueError:
        return None


class SdkTransport:
    def __init__(
        self,
        base_url: str,
        token_source: Callable[[], str],
        timeout: float = 120.0,
        client: Any = None,
    ) -> None:
        self._openai, self._token, self._client = _import_openai(), token_source, client
        self._base_url, self._timeout = base_url.strip(), timeout

    def _client_for(self, token: str) -> Any:
        if self._client is None:
            self._client = self._openai.OpenAI(
                api_key=token, base_url=self._base_url, timeout=self._timeout, max_retries=0
            )
        return self._client

    def __call__(self, body: dict[str, Any]) -> dict[str, Any]:
        sdk, token = self._openai, self._token()
        try:
            client = self._client_for(token).with_options(api_key=token)
            response = client.chat.completions.create(**body)
        except sdk.APITimeoutError as exc:
            raise ProviderError(TIMEOUT) from exc
        except sdk.APIConnectionError as exc:
            raise ProviderError(UNREACHABLE) from exc
        except sdk.APIStatusError as exc:
            raise classify(
                exc.status_code, _json_or_none(exc.response), exc.response.headers
            ) from None
        except sdk.OpenAIError:
            raise ProviderError(MALFORMED) from None
        data = response.model_dump(exclude_none=True)
        if not data.get("choices"):
            raise ProviderError(MALFORMED, 200)
        return data


def sdk_transport(base_url: str, token_source: Callable[[], str], timeout: float) -> Transport:
    return SdkTransport(base_url, token_source, timeout)
