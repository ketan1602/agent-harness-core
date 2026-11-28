"""Minimal JSON Schema argument validation (object, typed properties, required, enum, array items, bounds).
Returns messages, never raises."""

from __future__ import annotations

from typing import Any

_TYPES: dict[str, type | tuple[type, ...]] = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "array": list,
    "object": dict,
}


def _type_ok(kind: str, value: Any) -> bool:
    if kind in ("integer", "number") and isinstance(value, bool):
        return False
    return kind in _TYPES and isinstance(value, _TYPES[kind])


def _bounds(name: str, spec: dict, value: Any) -> list[str]:
    out = []
    if isinstance(value, (int, float)) and "minimum" in spec and value < spec["minimum"]:
        out.append(f"argument '{name}' must be >= {spec['minimum']}")
    if isinstance(value, list) and len(value) < spec.get("minItems", 0):
        out.append(f"argument '{name}' needs at least {spec['minItems']} items")
    return out


def _check(name: str, spec: dict, value: Any) -> list[str]:
    kind = spec.get("type")
    if kind and not _type_ok(kind, value):
        return [f"argument '{name}' must be of type {kind}"]
    if "enum" in spec and value not in spec["enum"]:
        return [f"argument '{name}' must be one of {spec['enum']}"]
    errors = _bounds(name, spec, value)
    if kind == "array" and "items" in spec:
        errors += [e for i, v in enumerate(value) for e in _check(f"{name}[{i}]", spec["items"], v)]
    return errors


def validate(schema: dict, arguments: Any) -> list[str]:
    if not isinstance(arguments, dict):
        return ["arguments must be an object"]
    props = schema.get("properties", {})
    errors = [
        f"missing required argument '{k}'" for k in schema.get("required", []) if k not in arguments
    ]
    for key, value in arguments.items():
        if key in props:
            errors += _check(key, props[key], value)
        elif schema.get("additionalProperties", True) is False:
            errors.append(f"unexpected argument '{key}'")
    return errors
