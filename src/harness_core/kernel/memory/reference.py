"""Reference plugin backed by MemoryFiles and SessionStore, so the seam is exercised end to end.
Recall draws on MEMORY.md and the session history, never on USER.md (personal notes)."""

from __future__ import annotations

import re

from harness_core.kernel.memory.files import MEMORY, MemoryFiles
from harness_core.kernel.memory.history import SessionStore

_WORD = re.compile(r"\w+")
_TAG = re.compile(r"[^\w.-]")


class LocalMemoryPlugin:
    name = "local"

    def __init__(self, files: MemoryFiles, store: SessionStore | None = None) -> None:
        self._files, self._store = files, store

    def recall(self, query: str, limit: int) -> list[str]:
        words = {w.lower() for w in _WORD.findall(query)}
        notes = [e.text for e in reversed(self._files.entries(MEMORY))]
        found = [t for t in notes if words & {w.lower() for w in _WORD.findall(t)}]
        if self._store is not None:
            found += [f"[{h.role}] {h.snippet}" for h in self._store.search(query, limit)]
        return found[:limit]

    def remember(self, text: str, tags: tuple[str, ...] = ()) -> None:
        label = "".join(f"[{_TAG.sub('', t)}]" for t in tags if _TAG.sub("", t))
        self._files.append(MEMORY, f"{label} {text}".strip())
