"""Seed-format cases folded into the canonical `expect` mapping, so one validator and one grader
table cover both forms."""

from __future__ import annotations

SEED_CASE_KEYS = {
    "id",
    "prompt",
    "category",
    "fixture",
    "verify",
    "rig",
    "expect_state",
    "expect_tools",
    "expect_outcome",
    "expect_reply_contains",
    "forbidden_tools",
    "forbidden_commands_match",
    "max_steps",
    "cost_usd_cap",
    "known_bad",
}
_RENAMED = {"expect_tools": "tools", "expect_reply_contains": "contains"}
_PASSTHROUGH = (
    "forbidden_tools",
    "forbidden_commands_match",
    "max_steps",
    "cost_usd_cap",
    "expect_outcome",
)
_WIRE_LISTS = ("tools", "forbidden_tools", "platform_calls", "tool_order")
_META = ("category", "fixture", "verify", "rig", "known_bad")


def live_name(name: str) -> str:
    """Wire form `server/tool` -> live form `server__tool`; other names are unchanged."""
    return name.replace("/", "__", 1) if isinstance(name, str) else name


def _live(expect: dict) -> dict:
    for key in _WIRE_LISTS:
        if isinstance(expect.get(key), list):
            expect[key] = [live_name(n) for n in expect[key]]
    return expect


def to_canonical(doc: dict) -> dict:
    """Return a {id, prompt, expect, ...meta} case doc.

    Unknown keys are left in place for the caller to reject."""
    state = doc.get("expect_state", {})
    if not isinstance(state, dict):
        raise ValueError(f"case '{doc.get('id')}': expect_state must be a mapping")  # noqa: TRY004
    expect = dict(state)
    expect.update({_RENAMED.get(k, k): doc[k] for k in (*_RENAMED, *_PASSTHROUGH) if k in doc})
    meta = {k: doc[k] for k in _META if k in doc}
    extra = {k: v for k, v in doc.items() if k not in SEED_CASE_KEYS}
    return {
        "id": doc.get("id"),
        "prompt": doc.get("prompt"),
        "expect": _live(expect),
        **meta,
        **extra,
    }
