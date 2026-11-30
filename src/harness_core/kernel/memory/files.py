"""Plain-text memory files: MEMORY.md (the agent's own notes) and USER.md (what it knows about the
user), inside a directory the caller supplies. There is no default location.

On-disk format: one entry per line, `<UTC ISO timestamp>Z | <text>`. Every write is scrubbed of
credentials, collapsed to a single line, size-capped (a loud ToolError, never silent truncation),
idempotent for an identical entry, and atomic (temp file + rename). Single process: writers are
serialised by a per-file lock; there is no cross-process locking.

Everything stored here was written by the model at some point, so it is attacker-influenced data.
It must reach a prompt only through `memory.layer`, which wraps it as untrusted data."""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from harness_core.kernel.fsutil import atomic_write
from harness_core.kernel.scrub import scrub_text
from harness_core.kernel.tools.errors import ToolError

MEMORY = "MEMORY.md"
USER = "USER.md"
NAMES = (MEMORY, USER)
DEFAULT_MAX_CHARS = 4000
_LINE = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) \| (.*)$")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_LOCKS: dict[str, threading.Lock] = {}
_GUARD = threading.Lock()


@dataclass(frozen=True)
class Entry:
    ts: str
    text: str


def _lock_for(path: Path) -> threading.Lock:
    with _GUARD:
        return _LOCKS.setdefault(str(path), threading.Lock())


def _clean(text: str) -> str:
    one_line = " ".join(_CONTROL.sub(" ", scrub_text(text)).split())
    if not one_line:
        raise ToolError("memory entry is empty")
    return one_line


def parse(content: str) -> list[Entry]:
    out = []
    for line in content.splitlines():
        if line.strip():
            m = _LINE.match(line)
            out.append(Entry(m.group(1), m.group(2)) if m else Entry("", line.strip()))
    return out


class MemoryFiles:
    def __init__(
        self,
        root: str | Path,
        max_chars: int = DEFAULT_MAX_CHARS,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if max_chars < 1:
            raise ValueError("max_chars must be positive")
        self._root, self.max_chars, self._clock = Path(root).resolve(), max_chars, clock

    def _locate(self, filename: str) -> Path:
        path = self._root / filename
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ToolError(f"memory file '{filename}' is not a regular file")
        if path.resolve().parent != self._root:
            raise ToolError(f"memory file '{filename}' escapes the memory directory")
        return path

    def _path(self, name: str) -> Path:
        if name not in NAMES:
            raise ToolError(f"unknown memory file; expected one of {', '.join(NAMES)}")
        return self._locate(name)

    def read(self, name: str) -> str:
        path = self._path(name)
        return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""

    def entries(self, name: str) -> list[Entry]:
        return parse(self.read(name))

    def _stamp(self) -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self._clock()))

    def _store(self, path: Path, content: str) -> None:
        if len(content) > self.max_chars:
            raise ToolError(
                f"memory file is full: {len(content)} chars exceeds the cap of {self.max_chars}; "
                "consolidate with replace"
            )
        atomic_write(path, content)

    def append(self, name: str, text: str) -> bool:
        """Add one timestamped entry. Returns False (and writes nothing) if it already exists."""
        path, entry = self._path(name), _clean(text)
        with _lock_for(path):
            current = self.read(name)
            if entry in {e.text for e in parse(current)}:
                return False
            sep = "" if not current or current.endswith("\n") else "\n"
            self._store(path, f"{current}{sep}{self._stamp()} | {entry}\n")
        return True

    def _lines(self, text: str) -> list[str]:
        seen: dict[str, str] = {}
        for raw in text.splitlines():
            m = _LINE.match(raw.strip())
            ts, body = (m.group(1), m.group(2)) if m else (self._stamp(), raw)
            if body.strip():
                seen.setdefault(_clean(body), ts)
        return [f"{ts} | {body}\n" for body, ts in seen.items()]

    def replace(self, name: str, text: str) -> int:
        """Replace the whole file with the lines of `text`. The previous content is kept as
        `<name>.bak` (one generation), which is what makes the write reversible."""
        path, lines = self._path(name), self._lines(text)
        with _lock_for(path):
            previous = self.read(name)
            self._store(path, "".join(lines))
            if previous.strip():
                atomic_write(self._locate(name + ".bak"), previous)
        return len(lines)
