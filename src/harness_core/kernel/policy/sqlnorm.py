"""SQL normalisation for the guard: a statement text becomes canonical views.

Views: `stmt` (statements split on `;`, comments removed, string literals and quoted identifiers
masked, whitespace collapsed, upper-cased) and `text` (comments removed, literals kept, so dynamic
SQL such as EXECUTE '...' stays visible). Literals are masked under both quote-escape conventions
(doubled quote, backslash) and statements from either parse are scanned, so an escape trick can
only add statements to scan, never hide one. Pure functions, no I/O.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator, Mapping
from typing import Any

_MAX_DEPTH = 4
_WS = re.compile(r"\s+")


def _alternation(literal: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?P<lit>{literal})|(?P<ident>\"(?:[^\"]|\"\")*\"|`[^`]*`)"
        r"|(?P<vcomment>/\*!\d*(?P<vbody>.*?)\*/)|(?P<comment>--[^\n]*|/\*.*?\*/)"
        r"|(?P<dollar>\$(?P<tag>\w*)\$.*?\$(?P=tag)\$)",
        re.DOTALL,
    )


_STANDARD = _alternation(r"'(?:[^']|'')*'")
_BACKSLASH = _alternation(r"'(?:[^'\\]|\\.|'')*'")


def _rewrite(rx: re.Pattern[str], text: str, keep_literals: bool) -> str:
    def sub(m: re.Match[str]) -> str:
        if m.group("vcomment") is not None:  # executes in some engines: keep the body visible
            return " " + _rewrite(rx, m.group("vbody"), keep_literals) + " "
        if m.group("comment") is not None:
            return " "
        if keep_literals:
            return m.group(0)
        return "@ID" if m.group("ident") is not None else "''"

    return rx.sub(sub, text)


def _strings(arguments: Mapping[str, Any] | list | str, depth: int = 0) -> Iterator[str]:
    if isinstance(arguments, str):
        yield arguments
    elif depth < _MAX_DEPTH and isinstance(arguments, Mapping):
        for value in arguments.values():
            yield from _strings(value, depth + 1)
    elif depth < _MAX_DEPTH and isinstance(arguments, list):
        for value in arguments:
            yield from _strings(value, depth + 1)


def _squash(text: str) -> str:
    return _WS.sub(" ", unicodedata.normalize("NFKC", text)).strip().upper()


def _statements(text: str) -> list[str]:
    return [s for s in (_squash(p) for p in text.split(";")) if s]


def sql_views(_name: str, arguments: Mapping[str, Any]) -> dict[str, list[str]]:
    stmts: list[str] = []
    texts: list[str] = []
    for source in _strings(arguments):
        for rx in (_STANDARD, _BACKSLASH):
            stmts += _statements(_rewrite(rx, source, keep_literals=False))
            texts.append(_squash(_rewrite(rx, source, keep_literals=True)))
    return {"stmt": stmts, "text": texts}
