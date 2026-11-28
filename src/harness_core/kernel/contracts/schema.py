"""JSON Schema export for every contract."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from harness_core.kernel.contracts.invocation import InvocationRequest, InvocationResponse
from harness_core.kernel.contracts.tools import ToolCall, ToolResult
from harness_core.kernel.contracts.trace import TraceEvent

MODELS: tuple[type[BaseModel], ...] = (
    ToolCall,
    ToolResult,
    TraceEvent,
    InvocationRequest,
    InvocationResponse,
)


def json_schemas() -> dict[str, dict]:
    return {m.__name__: m.model_json_schema() for m in MODELS}


def export(directory: Path) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, schema in json_schemas().items():
        path = directory / f"{name}.schema.json"
        path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n")
        paths.append(path)
    return paths
