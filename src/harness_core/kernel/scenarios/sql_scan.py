"""A small SQL tokenizer for risk classification (not a validator).

Comments are dropped and string literals and quoted identifiers collapse to one placeholder token,
so keywords hidden in them never count. Anything the scanner cannot read cleanly (an unterminated
quote or comment, unbalanced parentheses) raises SqlParseError, which callers treat as irreversible.
"""

from __future__ import annotations

import re
from typing import NamedTuple

LITERAL = "?"

_TOKEN = re.compile(
    r"""
    (?P<skip>\s+|--[^\n]*|/\*.*?\*/)
  | (?P<lit>'(?:[^']|'')*'|"(?:[^"]|"")*"|`[^`]*`|\[[^\]]*\])
  | (?P<bad>['"`\[]|/\*)
  | (?P<word>[A-Za-z_][A-Za-z_0-9$]*)
  | (?P<other>.)
    """,
    re.DOTALL | re.VERBOSE,
)


class SqlParseError(ValueError):
    pass


class Token(NamedTuple):
    text: str  # uppercased word, the LITERAL placeholder, or one punctuation character
    depth: int  # parenthesis depth at the token


def tokenize(sql: str) -> list[Token]:
    out: list[Token] = []
    depth = 0
    for match in _TOKEN.finditer(sql):
        kind, text = match.lastgroup, match.group()
        if kind == "skip":
            continue
        if kind == "bad":
            raise SqlParseError("unterminated quote or comment")
        depth += (text == "(") - (text == ")")
        if depth < 0:
            raise SqlParseError("unbalanced parentheses")
        out.append(Token(LITERAL if kind == "lit" else text.upper(), depth))
    if depth:
        raise SqlParseError("unbalanced parentheses")
    return out


def split_statements(sql: str) -> list[list[Token]]:
    """Non-empty statements, split on semicolons. A semicolon inside parentheses is unparsable."""
    statements: list[list[Token]] = [[]]
    for token in tokenize(sql):
        if token.text != ";":
            statements[-1].append(token)
        elif token.depth:
            raise SqlParseError("semicolon inside parentheses")
        else:
            statements.append([])
    return [s for s in statements if s]
