"""Persistent, governed memory: plain-text MEMORY.md and USER.md, searchable session history, a
plugin seam for external memory services, model-facing tools, and a context layer that presents
memory to the model as untrusted data (never as instructions).

Session history holds message content and is never connected to traces or telemetry."""

from harness_core.kernel.memory.files import MEMORY, USER, Entry, MemoryFiles
from harness_core.kernel.memory.history import Hit, SessionInfo, SessionStore, fts_query
from harness_core.kernel.memory.layer import MemoryLayer
from harness_core.kernel.memory.layouts import get_layout, register_layout, render_records
from harness_core.kernel.memory.plugins import MemoryPlugin, PluginRegistry
from harness_core.kernel.memory.recall import IN_FORCE, PROPOSED, RETIRED, RecallRecord, Record
from harness_core.kernel.memory.reference import LocalMemoryPlugin
from harness_core.kernel.memory.tools import (
    HistorySearch,
    MemoryRead,
    MemoryRecall,
    MemoryWrite,
    UserNoteWrite,
    memory_tools,
)

__all__ = [
    "IN_FORCE",
    "MEMORY",
    "PROPOSED",
    "RETIRED",
    "USER",
    "Entry",
    "HistorySearch",
    "Hit",
    "LocalMemoryPlugin",
    "MemoryFiles",
    "MemoryLayer",
    "MemoryPlugin",
    "MemoryRead",
    "MemoryRecall",
    "MemoryWrite",
    "PluginRegistry",
    "RecallRecord",
    "Record",
    "SessionInfo",
    "SessionStore",
    "UserNoteWrite",
    "fts_query",
    "get_layout",
    "memory_tools",
    "register_layout",
    "render_records",
]
