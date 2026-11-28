"""Risk tier of one SQL statement, from its first verb through a dispatch table.

READ: SELECT, EXPLAIN, and PRAGMA with a read-only name and no assignment.
REVERSIBLE_WRITE: INSERT, and UPDATE or DELETE that carry a WHERE at the statement's own level.
IRREVERSIBLE_WRITE: UPDATE or DELETE with no WHERE, REPLACE and INSERT OR REPLACE, DROP, TRUNCATE,
ALTER, and every verb not listed here (CREATE, ATTACH, VACUUM, ...), and anything unparsable.

Known limit: a WHERE is a WHERE, so `DELETE FROM t WHERE 1=1` is REVERSIBLE_WRITE here. A condition
that selects every row is for a hardline rule to refuse, not for this classifier.
"""

from __future__ import annotations

from collections.abc import Callable

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.scenarios.sql_scan import SqlParseError, Token, split_statements

READ, WRITE, IRREVERSIBLE = (
    RiskTier.READ,
    RiskTier.REVERSIBLE_WRITE,
    RiskTier.IRREVERSIBLE_WRITE,
)
READ_PRAGMAS = frozenset(
    {
        "TABLE_INFO", "TABLE_XINFO", "TABLE_LIST", "INDEX_LIST", "INDEX_INFO", "INDEX_XINFO",
        "FOREIGN_KEY_LIST", "DATABASE_LIST", "COLLATION_LIST", "COMPILE_OPTIONS", "FUNCTION_LIST",
        "INTEGRITY_CHECK", "QUICK_CHECK", "PAGE_COUNT","FREELIST_COUNT",
    }
)  # fmt: skip
_MAIN_VERBS = frozenset({"SELECT", "INSERT", "UPDATE", "DELETE", "REPLACE"})


def _has_where(tokens: list[Token]) -> bool:
    return any(t.text == "WHERE" and t.depth == 0 for t in tokens)


def _filtered(tokens: list[Token]) -> RiskTier:
    return WRITE if _has_where(tokens) else IRREVERSIBLE


def _insert(tokens: list[Token]) -> RiskTier:
    words = [t.text for t in tokens[:4]]
    return IRREVERSIBLE if words[1:3] == ["OR", "REPLACE"] else WRITE


def _pragma(tokens: list[Token]) -> RiskTier:
    if any(t.text == "=" for t in tokens):
        return IRREVERSIBLE
    names = [t.text for t in tokens[1:] if t.depth == 0 and t.text not in (".", "(", ")")]
    return READ if names and names[-1] in READ_PRAGMAS else IRREVERSIBLE


_BY_VERB: dict[str, Callable[[list[Token]], RiskTier]] = {
    "SELECT": lambda tokens: READ,
    "EXPLAIN": lambda tokens: READ,
    "PRAGMA": _pragma,
    "INSERT": _insert,
    "UPDATE": _filtered,
    "DELETE": _filtered,
}


def _main_tokens(tokens: list[Token]) -> list[Token]:
    """For WITH, the statement that follows the CTE list (CTE bodies sit inside parentheses)."""
    if tokens[0].text != "WITH":
        return tokens
    for i, token in enumerate(tokens):
        if token.depth == 0 and token.text in _MAIN_VERBS:
            return tokens[i:]
    return [Token("", 0)]


def statement_risk(tokens: list[Token]) -> RiskTier:
    main = _main_tokens(tokens)
    return _BY_VERB.get(main[0].text, lambda _tokens: IRREVERSIBLE)(main)


def classify(sql: object) -> RiskTier:
    """Tier of a SQL string. Not a string, unparsable, empty or multi-statement: irreversible."""
    if not isinstance(sql, str):
        return IRREVERSIBLE
    try:
        statements = split_statements(sql)
    except SqlParseError:
        return IRREVERSIBLE
    return statement_risk(statements[0]) if len(statements) == 1 else IRREVERSIBLE
