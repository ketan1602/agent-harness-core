# Adapted from agent-harness-core v1.5.1 (parse_decision fix): first complete JSON object.
"""Reply repair: normalise tool calls and the final text. Applied kinds are names, never content."""

from __future__ import annotations

import inspect
import json
import keyword
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from harness_core.adapters.normalize import normalize_choice
from harness_core.adapters.seam import Choice

FIRST_JSON = "first_json_object"
REPAIR_PROMPT = (
    "Your reply was not the required JSON object. "
    "Reply again with ONLY that JSON object, nothing else."
)
_DECLARED = {"integer": int, "number": float}


def first_json_object(text: str) -> str | None:
    """The first complete JSON object in text, or None."""
    decoder, start = json.JSONDecoder(), text.find("{")
    while start != -1:
        try:
            obj, end = decoder.raw_decode(text, start)
        except ValueError:
            start = text.find("{", start + 1)
            continue
        if isinstance(obj, dict):
            return text[start:end]
        start = text.find("{", start + 1)
    return None


def _stub(spec: Mapping[str, Any]) -> Callable[..., None]:
    """A callable whose signature carries the declared numeric types of an OpenAI function spec."""
    fn = spec.get("function", spec)
    props = (fn.get("parameters") or {}).get("properties") or {}
    params = [
        inspect.Parameter(key, inspect.Parameter.KEYWORD_ONLY, annotation=_DECLARED[prop["type"]])
        for key, prop in props.items()
        if isinstance(prop, Mapping)
        and prop.get("type") in _DECLARED
        and key.isidentifier()
        and not keyword.iskeyword(key)
    ]

    def stub(**_: Any) -> None:
        return None

    stub.__name__ = str(fn.get("name", ""))
    stub.__signature__ = inspect.Signature(params)  # type: ignore[attr-defined]
    return stub


def _arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def repair_tool_calls(
    message: Mapping[str, Any], tools: Sequence[Mapping[str, Any]]
) -> tuple[list[dict[str, Any]], list[str]]:
    stubs, calls, kinds = [_stub(t) for t in tools], [], []
    for raw in message.get("tool_calls") or []:
        fn = raw.get("function", {})
        choice = Choice(str(fn.get("name", "")), _arguments(fn.get("arguments")))
        fixed, applied = normalize_choice(choice, stubs)
        calls.append(
            {"id": str(raw.get("id", "")), "name": fixed.tool, "arguments": fixed.arguments}
        )
        kinds += applied
    return calls, kinds


def repair_content(content: str) -> tuple[str, list[str]]:
    first = first_json_object(content)
    if first is not None and first != content.strip():
        return first, [FIRST_JSON]
    return content, []
