"""Searchable session history on the standard-library sqlite3 with FTS5, ranked by bm25.

PRIVACY: this store holds message CONTENT, which the shared trace must never hold (decision D5).
It is therefore an explicit object the application constructs and passes in. It is never wired
into traces or telemetry, and nothing in this package emits its text to either. Text is scrubbed
of credentials before it is stored.

A user query is never passed to FTS5 as syntax: it is reduced to word tokens, each double-quoted,
so operators, column filters and quotes in the query are plain words. All values are bound
parameters."""

from __future__ import annotations

import re
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from harness_core.kernel.scrub import scrub_text
from harness_core.kernel.textutil import truncate

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_ROLE = re.compile(r"^[a-z][a-z_]{0,31}$")
_WORD = re.compile(r"\w+")
MAX_QUERY_TOKENS, MAX_TOKEN_CHARS, MAX_LIMIT, SNIPPET_CHARS = 16, 64, 50, 240
_SCHEMA = (
    (
        "CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, session_id TEXT NOT NULL,"
        " role TEXT NOT NULL, ts REAL NOT NULL, text TEXT NOT NULL)"
    ),
    "CREATE INDEX IF NOT EXISTS messages_ts ON messages(ts)",
    (
        "CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(text, content='messages',"
        " content_rowid='id')"
    ),
    (
        "CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN INSERT INTO"
        " messages_fts(rowid, text) VALUES (new.id, new.text); END"
    ),
    (
        "CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN INSERT INTO"
        " messages_fts(messages_fts, rowid, text) VALUES ('delete', old.id, old.text); END"
    ),
)
_SEARCH = (
    "SELECT m.session_id, m.role, m.ts, snippet(messages_fts, 0, '[', ']', '...', 16),"
    " bm25(messages_fts) FROM messages_fts JOIN messages m ON m.id = messages_fts.rowid"
    " WHERE messages_fts MATCH ?{scope} ORDER BY bm25(messages_fts), m.id LIMIT ?"
)


@dataclass(frozen=True)
class Hit:
    session_id: str
    role: str
    ts: float
    snippet: str
    score: float  # higher is better (negated bm25)


@dataclass(frozen=True)
class SessionInfo:
    session_id: str
    messages: int
    first_ts: float
    last_ts: float


def fts_query(query: str) -> str:
    """Quote word tokens so no query text can be FTS5 syntax. Empty string means no usable words."""
    words = _WORD.findall(query[:1000])[:MAX_QUERY_TOKENS]
    return " OR ".join(f'"{w[:MAX_TOKEN_CHARS]}"' for w in words)


class SessionStore:
    def __init__(
        self,
        path: str | Path,
        clock: Callable[[], float] = time.time,
        max_text_chars: int = 20_000,
    ) -> None:
        self._clock, self._max_text, self._lock = clock, max_text_chars, threading.Lock()
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        try:
            with self._db:
                for statement in _SCHEMA:
                    self._db.execute(statement)
        except sqlite3.OperationalError as exc:
            raise RuntimeError(f"session history needs SQLite with FTS5: {exc}") from exc

    def record(self, session_id: str, role: str, text: str) -> int | None:
        """Store one message. Returns its id, or None when the text is blank (nothing to index)."""
        if not _ID.match(session_id) or not _ROLE.match(role):
            raise ValueError("invalid session_id or role")
        body = truncate(scrub_text(text or ""), self._max_text).strip()
        if not body:
            return None
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT INTO messages(session_id, role, ts, text) VALUES (?, ?, ?, ?)",
                (session_id, role, self._clock(), body),
            )
        return cur.lastrowid

    def search(self, query: str, limit: int = 10, session_id: str | None = None) -> list[Hit]:
        match = fts_query(query)
        if not match:
            return []
        scope, args = (
            (" AND m.session_id = ?", [match, session_id]) if session_id else ("", [match])
        )
        args.append(max(1, min(int(limit), MAX_LIMIT)))
        with self._lock:
            rows = self._db.execute(_SEARCH.format(scope=scope), args).fetchall()
        return [
            Hit(s, r, ts, truncate(snip, SNIPPET_CHARS), -score) for s, r, ts, snip, score in rows
        ]

    def sessions(self) -> list[SessionInfo]:
        with self._lock:
            rows = self._db.execute(
                "SELECT session_id, COUNT(*), MIN(ts), MAX(ts) FROM messages"
                " GROUP BY session_id ORDER BY MAX(ts) DESC"
            ).fetchall()
        return [SessionInfo(*row) for row in rows]

    def purge_before(self, ts: float) -> int:
        with self._lock, self._db:
            return self._db.execute("DELETE FROM messages WHERE ts < ?", (ts,)).rowcount

    def close(self) -> None:
        with self._lock:
            self._db.close()
