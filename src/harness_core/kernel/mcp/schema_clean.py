"""Sanitising of what a server says about its tools. Descriptions are cleaned and capped; a schema is
rebuilt from a whitelist of keywords (so nothing malformed ever reaches the validator or the model) or
rejected with a reason."""

from __future__ import annotations

import json
import re
from typing import Any

from harness_core.kernel.mcp.text import clean_text

_TYPES = {"string", "integer", "number", "boolean", "array", "object"}
_KEY = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
MAX_DEPTH, MAX_NODES, MAX_PROPS, MAX_ENUM = 8, 2000, 100, 100


class SchemaRejected(ValueError):
    """The schema cannot be used; the message is a short reason that is safe to log."""


def describe(server: str, remote_name: str, text: object, limit: int) -> str:
    """Capped, cleaned and labelled as external: the model sees where the words came from."""
    prefix = f"(external tool from MCP server '{server}') "
    body = clean_text(text, max(limit - len(prefix), 1))
    return prefix + (body or clean_text(remote_name, 64))


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _scalar_list(value: Any) -> bool:
    ok = (str, int, float, bool, type(None))
    return (
        isinstance(value, list) and len(value) <= MAX_ENUM and all(isinstance(v, ok) for v in value)
    )


def _keys(table: Any, what: str) -> dict[str, Any]:
    if not isinstance(table, dict) or len(table) > MAX_PROPS:
        raise SchemaRejected(f"{what} is not a bounded object")
    if not all(isinstance(k, str) and _KEY.match(k) for k in table):
        raise SchemaRejected(f"{what} has an invalid property name")
    return table


class _Cleaner:
    def __init__(self, max_description: int) -> None:
        self._max_description, self._nodes = max_description, 0

    def node(self, spec: Any, depth: int) -> dict[str, Any]:
        self._nodes += 1
        if depth > MAX_DEPTH or self._nodes > MAX_NODES:
            raise SchemaRejected("schema is nested too deeply or has too many nodes")
        if not isinstance(spec, dict):
            raise SchemaRejected("a property schema is not an object")
        out: dict[str, Any] = {}
        kind = spec.get("type")
        if isinstance(kind, str) and kind in _TYPES:  # a union of types is dropped, not guessed at
            out["type"] = kind
        if _scalar_list(spec.get("enum")):
            out["enum"] = list(spec["enum"])
        out.update({k: spec[k] for k in ("minimum", "maximum") if _number(spec.get(k))})
        if isinstance(spec.get("minItems"), int) and not isinstance(spec["minItems"], bool):
            out["minItems"] = max(spec["minItems"], 0)
        if isinstance(spec.get("additionalProperties"), bool):
            out["additionalProperties"] = spec["additionalProperties"]
        if "description" in spec:
            out["description"] = clean_text(spec["description"], self._max_description)
        self._children(spec, out, depth)
        return out

    def _children(self, spec: dict[str, Any], out: dict[str, Any], depth: int) -> None:
        if "items" in spec:
            out["items"] = self.node(spec["items"], depth + 1)
        if "properties" in spec:
            props = _keys(spec["properties"], "properties")
            out["properties"] = {k: self.node(v, depth + 1) for k, v in props.items()}
        required = spec.get("required")
        if isinstance(required, list) and all(
            isinstance(r, str) and _KEY.match(r) for r in required
        ):
            out["required"] = required[:MAX_PROPS]
        for union in ("anyOf", "oneOf"):
            options = spec.get(union)
            if isinstance(options, list) and len(options) <= 8:
                out[union] = [self.node(o, depth + 1) for o in options]


def clean_schema(schema: Any, *, max_chars: int, max_description: int) -> dict[str, Any]:
    """A rebuilt object schema, or SchemaRejected."""
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise SchemaRejected("not an object schema")
    if len(json.dumps(schema, default=str)) > max_chars * 20:
        raise SchemaRejected("schema is far too large")
    cleaned = _Cleaner(max_description).node(schema, 0)
    cleaned.setdefault("properties", {})
    cleaned["type"] = "object"
    if len(json.dumps(cleaned)) > max_chars:
        raise SchemaRejected("schema exceeds the size limit")
    return cleaned
