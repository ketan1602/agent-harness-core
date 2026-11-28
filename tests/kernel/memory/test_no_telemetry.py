"""Memory content never reaches traces or telemetry, and this package does not touch either."""

import ast
import json
from pathlib import Path

import harness_core.kernel.memory as pkg
from harness_core.kernel.loop import build_loop
from harness_core.kernel.memory import MemoryFiles, SessionStore, memory_tools
from harness_core.kernel.tools import ToolRegistry
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FINAL, ScriptedProvider, call_reply

FORBIDDEN = ("harness_core.kernel.trace", "Telemetry", "TraceEvent", "ContentRecorder")


def _imported_names(path):
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom):
            yield node.module or ""
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.Import):
            yield from (a.name for a in node.names)


def test_package_imports_nothing_from_trace_or_telemetry():
    for path in Path(pkg.__file__).parent.glob("*.py"):
        names = list(_imported_names(path))
        assert not [n for n in names if any(f in n for f in FORBIDDEN)], path.name


def test_run_emits_no_memory_or_history_content_to_telemetry(tmp_path):
    marker = "zebra-quartz-7731"
    files = MemoryFiles(tmp_path / "m")
    store = SessionStore(tmp_path / "h.sqlite")
    store.record("s1", "user", f"history holds {marker}")
    tel = InMemoryTelemetry()
    loop = build_loop(
        ScriptedProvider(
            call_reply("memory_write", {"text": f"note {marker}"}),
            call_reply("history_search", {"query": marker}),
            call_reply("memory_read", {"name": "memory"}),
            FINAL,
        ),
        ToolRegistry(memory_tools(files, store)),
        tel,
        allow=["memory_write", "history_search", "memory_read"],
    )
    res = loop.run("go")
    assert marker in str(res.messages)  # the model did see it
    dumped = json.dumps([e.model_dump() for e in tel.events], default=str)
    assert tel.events and marker not in dumped
    store.close()
