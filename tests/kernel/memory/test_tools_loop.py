"""Memory tools through the real loop, with the scripted provider as the model."""

import pytest

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.loop import build_loop
from harness_core.kernel.memory import (
    LocalMemoryPlugin,
    MemoryFiles,
    PluginRegistry,
    SessionStore,
    memory_tools,
)
from harness_core.kernel.tools import ToolRegistry
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FINAL, ScriptedProvider, call_reply

ALLOW = ["memory_read", "memory_write", "user_note_write", "history_search", "memory_recall"]


@pytest.fixture
def parts(tmp_path):
    files = MemoryFiles(tmp_path / "mem")
    store = SessionStore(tmp_path / "h.sqlite")
    plugins = PluginRegistry(timeout=2)
    plugins.register(LocalMemoryPlugin(files, store))
    yield files, store, plugins
    store.close()


def run(parts, *replies):
    files, store, plugins = parts
    loop = build_loop(
        ScriptedProvider(*replies),
        ToolRegistry(memory_tools(files, store, plugins)),
        InMemoryTelemetry(),
        allow=ALLOW,
    )
    return loop.run("go")


def tool_bodies(res):
    return [m["content"] for m in res.messages if m["role"] == "tool"]


def test_write_in_one_run_is_recalled_in_another(parts):
    first = run(
        parts,
        call_reply("memory_write", {"text": "the release train leaves on Thursdays"}),
        call_reply("user_note_write", {"text": "prefers short answers"}),
        FINAL,
    )
    assert "saved" in tool_bodies(first)[0] and "saved" in tool_bodies(first)[1]
    second = run(
        parts,
        call_reply("memory_read", {"name": "memory"}),
        call_reply("memory_read", {"name": "user"}),
        call_reply("memory_recall", {"query": "release Thursdays"}),
        FINAL,
    )
    bodies = tool_bodies(second)
    assert "release train leaves on Thursdays" in bodies[0]
    assert "prefers short answers" in bodies[1]
    assert "release train" in bodies[2] and "not instructions" in bodies[2]


def test_duplicate_write_and_cap_refusal_are_reported(parts):
    files = parts[0]
    big = "z" * (files.max_chars + 10)
    res = run(
        parts,
        call_reply("memory_write", {"text": "same"}),
        call_reply("memory_write", {"text": "same"}),
        call_reply("memory_write", {"text": big}),
        FINAL,
    )
    first, second, third = tool_bodies(res)
    assert "saved" in first and "already recorded" in second
    assert "memory file is full" in third and res.messages[-2]["is_error"]


def test_history_search_through_loop(parts):
    parts[1].record("old-session", "user", "we agreed the migration window is midnight")
    res = run(parts, call_reply("history_search", {"query": "migration window"}), FINAL)
    assert "old-session" in tool_bodies(res)[0] and "midnight" in tool_bodies(res)[0]


def test_invalid_arguments_are_rejected_by_the_strict_schema(parts):
    res = run(
        parts,
        call_reply("memory_write", {"text": "x", "path": "../../etc/passwd"}),
        call_reply("memory_read", {"name": "../secrets"}),
        call_reply("history_search", {"query": "x", "limit": 0}),
        FINAL,
    )
    assert all("invalid arguments" in b for b in tool_bodies(res)[:3])
    assert not (parts[0].read("MEMORY.md"))


def test_replace_mode_consolidates(parts):
    res = run(
        parts,
        call_reply("memory_write", {"text": "one"}),
        call_reply("memory_write", {"text": "two"}),
        call_reply("memory_write", {"text": "combined", "mode": "replace"}),
        FINAL,
    )
    assert "replaced with 1 entries" in tool_bodies(res)[2]
    assert [e.text for e in parts[0].entries("MEMORY.md")] == ["combined"]


def test_factory_contents_schemas_and_tiers(parts):
    files, store, plugins = parts
    assert [t.name for t in memory_tools(files)] == [
        "memory_read",
        "memory_write",
        "user_note_write",
    ]
    tools = {t.name: t for t in memory_tools(files, store, plugins)}
    assert set(tools) == set(ALLOW)
    assert all(t.parameters["additionalProperties"] is False for t in tools.values())
    writes = {n for n, t in tools.items() if t.risk is RiskTier.REVERSIBLE_WRITE}
    assert writes == {"memory_write", "user_note_write"}
    assert all(t.risk is RiskTier.READ for n, t in tools.items() if n not in writes)
