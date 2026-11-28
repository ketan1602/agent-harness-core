"""Model endpoint settings from the environment. A missing value is a loud error; there is no
default address, key or model. LLM_BASE_URL follows the OpenAI SDK convention and already
includes any /v1 segment. LLM_TRANSPORT (optional) picks the transport by name."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

from harness_core.kernel.provider.errors import ConfigError

KEY_ENV, URL_ENV, MODEL_ENV = "LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL"
TRANSPORT_ENV, DEFAULT_TRANSPORT = "LLM_TRANSPORT", "httpx"


@dataclass(frozen=True)
class LlmSettings:
    base_url: str
    model: str
    api_key: str = field(default="", repr=False)
    transport: str = DEFAULT_TRANSPORT


def chat_url(base_url: str) -> str:
    """The completions endpoint for a base URL: `{base_url}/chat/completions`."""
    return f"{base_url.strip().rstrip('/')}/chat/completions"


def load_settings(env: Mapping[str, str] | None = None, require_key: bool = True) -> LlmSettings:
    """Read LLM_BASE_URL, LLM_MODEL and (unless a token source supplies it) LLM_API_KEY."""
    source = dict(os.environ if env is None else env)
    names = [URL_ENV, MODEL_ENV, *([KEY_ENV] if require_key else [])]
    values = {name: source.get(name, "").strip() for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise ConfigError(f"{', '.join(missing)} must be set (see .env.example)")
    transport = source.get(TRANSPORT_ENV, "").strip() or DEFAULT_TRANSPORT
    return LlmSettings(values[URL_ENV], values[MODEL_ENV], values.get(KEY_ENV, ""), transport)
