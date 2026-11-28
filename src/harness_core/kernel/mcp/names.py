"""Wire names for remote tools. A remote name is untrusted text; the name offered to the model is always
`<server>__<tool>` in the charset providers accept, so a remote tool can never shadow a local one."""

from __future__ import annotations

import hashlib
import re
import unicodedata

MAX_NAME = 64
MAX_REMOTE = 128
_SERVER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,31}$")
_OUTSIDE = re.compile(r"[^A-Za-z0-9_-]")


def check_server(server: str) -> str:
    if not isinstance(server, str) or not _SERVER.match(server):
        raise ValueError("McpToolSet 'server' must be 1-32 letters, digits or hyphens")
    return server


def valid_remote(name: object) -> bool:
    return isinstance(name, str) and 0 < len(name) <= MAX_REMOTE


def wire_name(server: str, remote: str) -> str:
    """Normalised to [A-Za-z0-9_-] (so `../`, dots and unicode tricks become underscores) and at most
    64 characters; a longer name is cut and tagged with a short hash of the original to stay unique."""
    safe = _OUTSIDE.sub("_", unicodedata.normalize("NFKC", remote))
    name = f"{server}__{safe}"
    if len(name) <= MAX_NAME:
        return name
    digest = hashlib.sha256(remote.encode()).hexdigest()[:8]
    return f"{name[: MAX_NAME - 9]}_{digest}"
