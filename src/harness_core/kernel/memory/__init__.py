"""Persistent, governed memory: plain-text MEMORY.md and USER.md, searchable session history, a
plugin seam for external memory services, model-facing tools, and a context layer that presents
memory to the model as untrusted data (never as instructions).

Session history holds message content and is never connected to traces or telemetry."""

from harness_core.kernel.memory.files import MEMORY, USER, Entry, MemoryFiles
from harness_core.kernel.memory.history import Hit, SessionInfo, SessionStore, fts_query
from harness_core.kernel.memory.layer import MemoryLayer
from harness_core.kernel.memory.plugins import MemoryPlugin, PluginRegistry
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
    "MEMORY",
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
    "SessionInfo",
    "SessionStore",
    "UserNoteWrite",
    "fts_query",
    "memory_tools",
]
