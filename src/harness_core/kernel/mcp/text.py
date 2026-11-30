"""Cleaning of text that came from a server. Nothing a server sends is trusted, so anything shown in an
error or a description is stripped of control and format characters, scrubbed of secrets and capped."""

from __future__ import annotations

import unicodedata

from harness_core.kernel.scrub import scrub_text

_KEEP = {"\n", "\t"}
_DROPPED = {"Cc", "Cf", "Co", "Cs", "Cn", "Zl", "Zp"}


def clean_text(value: object, limit: int, *, keep_newlines: bool = False) -> str:
    """A string with control, format and unassigned characters removed, secret-looking strings redacted
    and at most `limit` characters (an ellipsis marks a cut). Non-strings give an empty string."""
    if not isinstance(value, str):
        return ""
    text = unicodedata.normalize("NFKC", value[: limit * 4 + 64])
    keep = _KEEP if keep_newlines else set()
    out = "".join(
        ch if ch in keep or unicodedata.category(ch) not in _DROPPED else " " for ch in text
    )
    out = scrub_text(" ".join(out.split()) if not keep_newlines else out.strip())
    return out if len(out) <= limit else out[: max(limit - 1, 0)] + "\u2026"
