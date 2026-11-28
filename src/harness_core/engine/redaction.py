"""Content rule: no prompts, replies or secrets in records or events.

`redact` masks secrets in free text before storage. `assert_content_free` is the guard at
port boundaries (outbox, audit): it rejects content-like keys and secret-looking values.
"""

import re

from .errors import ContentRejected

FORBIDDEN_KEYS = frozenset(
    {
        "prompt",
        "reply",
        "secret",
        "password",
        "api_key",
        "token_value",
        "messages",
        "content",
        "completion",
        "response_body",
        "authorization",
        "credential",
    }
)
_SECRET = re.compile(r"sk-[A-Za-z0-9_\-]{8,}|Bearer\s+[A-Za-z0-9._~+/\-]+=*")
MASK = "[REDACTED]"


def redact(text: str | None) -> str | None:
    """Mask API keys and bearer tokens in free text. None passes through."""
    return None if text is None else _SECRET.sub(MASK, text)


def assert_content_free(value, path: str = "record") -> None:
    """Raise ContentRejected for a forbidden key or a secret-looking string, at any depth."""
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key).lower() in FORBIDDEN_KEYS:
                raise ContentRejected(f"{path}: content-like field {key!r} is not allowed")
            assert_content_free(item, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for item in value:
            assert_content_free(item, path)
    elif isinstance(value, str) and _SECRET.search(value):
        raise ContentRejected(f"{path}: value looks like a secret")
