"""Credential scrubbing at the sandbox boundary: an allow-listed environment for children and redaction of secret-looking output."""

from __future__ import annotations

import re
from collections.abc import Mapping

SAFE_ENV = ("PATH", "LANG", "LC_ALL", "TERM", "TMPDIR")
REDACTED = "[REDACTED]"
_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_\-]{6,}"),
    re.compile(r"\b(?:ghp|gho|ghs|glpat|xox[abp])[-_][A-Za-z0-9_\-]{8,}"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=\-]{8,}"),
    re.compile(
        r"(?i)\b([A-Z0-9_]*(?:token|secret|passw(?:or)?d|api[_-]?key|credential)[A-Z0-9_]*)\s*[=:]\s*\S+"
    ),
)


def _keep_name(match: re.Match[str]) -> str:
    return f"{match.group(1)}={REDACTED}"


def scrub_env(env: Mapping[str, str]) -> dict[str, str]:
    """Only allow-listed names reach a child process; everything else (tokens, keys) is dropped."""
    safe = {k: env[k] for k in SAFE_ENV if k in env}
    safe["PYTHONDONTWRITEBYTECODE"] = "1"
    return safe


def scrub_text(text: str) -> str:
    for rx in _PATTERNS:
        text = rx.sub(_keep_name if rx.groups else REDACTED, text)
    return text
