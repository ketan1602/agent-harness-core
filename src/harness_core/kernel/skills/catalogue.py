"""Level 1 of progressive disclosure: a short catalogue (name + description per skill) bounded by
a character budget, safe to put in a prompt or a tool description."""

from __future__ import annotations

from collections.abc import Sequence

DEFAULT_CATALOGUE_CHARS = 4000
_MIN_DESC = 40
_FOOTER_RESERVE = 80


def _line(name: str, description: str, cap: int) -> str:
    text = " ".join(description.split())
    if len(text) > cap:
        text = text[: cap - 1].rstrip() + "…"
    return f"- {name}: {text}"


def render(entries: Sequence[tuple[str, str]], max_chars: int) -> str:
    """One line per skill. Descriptions are shortened to share the budget; if the names alone do
    not fit, trailing skills are replaced by a count. The result never exceeds `max_chars`."""
    if not entries:
        return ""
    share = max_chars // len(entries)
    lines = [_line(n, d, max(_MIN_DESC, share - len(n) - 4)) for n, d in entries]
    if sum(len(x) + 1 for x in lines) - 1 <= max_chars:
        return "\n".join(lines)
    kept, used = [], 0
    for line in lines:
        if used + len(line) + 1 > max_chars - _FOOTER_RESERVE:
            break
        kept.append(line)
        used += len(line) + 1
    kept.append(f"- (+{len(lines) - len(kept)} more skills omitted: catalogue budget reached)")
    return "\n".join(kept)[:max_chars]
