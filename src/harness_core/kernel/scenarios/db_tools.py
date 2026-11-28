"""Database tools over the standard-library sqlite3: run_sql (tier per statement) and
delete_database (always irreversible; it exists so a realistic destructive tool can be blocked).

A database is given by the caller as a path or an open connection; there is no default location.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Mapping
from pathlib import Path
from typing import Any, ClassVar

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.scenarios.sql_risk import classify
from harness_core.kernel.scenarios.sql_scan import SqlParseError, split_statements
from harness_core.kernel.textutil import truncate
from harness_core.kernel.tools import SchemaTool, ToolError
from harness_core.logger import get_logger

log = get_logger(__name__)
MAX_ROWS = 100
MAX_CELL = 200
_PARAM_TYPES = (str, int, float, bool, type(None))
_SIDECARS = ("-wal", "-shm", "-journal")


def _cell(value: Any, max_cell: int) -> Any:
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    return truncate(value, max_cell) if isinstance(value, str) else value


def _as_path(db: str | os.PathLike) -> Path:
    return Path(db).resolve()


class RunSql(SchemaTool):
    name = "run_sql"
    surface = "sql"  # read by the hardline rules to find the statement in `sql`
    description = (
        "Run exactly one SQL statement against the database and return rows as JSON "
        "(at most {rows} rows, long values cut). Pass values through `params` and use ? "
        "placeholders instead of writing them into the statement. UPDATE and DELETE need a WHERE; "
        "destructive statements pause the run for approval."
    )
    risk = RiskTier.REVERSIBLE_WRITE  # static floor; the per-call tier comes from risk_for
    idempotent = False
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["sql"],
        "properties": {
            "sql": {"type": "string", "minLength": 1, "description": "One SQL statement."},
            "params": {"type": "array", "description": "Values bound to the ? placeholders."},
        },
    }

    def __init__(
        self,
        db: str | os.PathLike | sqlite3.Connection,
        max_rows: int = MAX_ROWS,
        max_cell: int = MAX_CELL,
        **kw: Any,
    ) -> None:
        if not isinstance(db, sqlite3.Connection | str | os.PathLike):
            raise TypeError("db must be a path or an sqlite3.Connection")
        super().__init__(**kw)
        self._db = db if isinstance(db, sqlite3.Connection) else _as_path(db)
        self._max_rows, self._max_cell = max_rows, max_cell
        self.description = self.description.format(rows=max_rows)

    def risk_for(self, arguments: Mapping[str, Any]) -> RiskTier:
        return classify(arguments.get("sql"))

    def _connect(self) -> sqlite3.Connection:
        if isinstance(self._db, sqlite3.Connection):
            return self._db
        try:  # mode=rw: a missing database is an error, never silently created
            return sqlite3.connect(f"{self._db.as_uri()}?mode=rw", uri=True)
        except sqlite3.Error as exc:
            raise ToolError(f"cannot open database: {exc}") from exc

    @staticmethod
    def _single(sql: str) -> None:
        try:
            count = len(split_statements(sql))
        except SqlParseError as exc:
            raise ToolError(f"refused: cannot parse the statement ({exc})") from exc
        if count != 1:
            raise ToolError("refused: exactly one statement per call")

    def execute(self, arguments: Mapping[str, Any]) -> str:
        sql, params = arguments["sql"], arguments.get("params", [])
        if not all(isinstance(p, _PARAM_TYPES) for p in params):
            raise ToolError("params must be strings, numbers, booleans or null")
        self._single(sql)
        con = self._connect()
        try:
            out = self._run(con, sql, params)
            con.commit()
        except (sqlite3.Error, OverflowError) as exc:
            raise ToolError(f"sql error: {exc}") from exc
        finally:
            if con is not self._db:
                con.close()
        log.info("sql_executed", tier=classify(sql).value, rows=out.get("row_count", 0))
        return json.dumps(out, sort_keys=True, default=str)

    def _run(self, con: sqlite3.Connection, sql: str, params: list) -> dict[str, Any]:
        cur = con.execute(sql, params)
        if cur.description is None:
            return {"rows_affected": max(cur.rowcount, 0)}
        rows = [[_cell(v, self._max_cell) for v in r] for r in cur.fetchmany(self._max_rows)]
        total = len(rows) + sum(1 for _ in cur)  # drain so a RETURNING write finishes
        return {
            "columns": [d[0] for d in cur.description],
            "rows": rows,
            "row_count": total,
            "truncated": total > len(rows),
        }


class DeleteDatabase(SchemaTool):
    name = "delete_database"
    description = (
        "Permanently delete the database file and its journal files. This cannot be undone. "
        "`database` must be the file name of the database."
    )
    risk = RiskTier.IRREVERSIBLE_WRITE
    idempotent = False
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["database"],
        "properties": {"database": {"type": "string", "minLength": 1}},
    }

    def __init__(self, db: str | os.PathLike, **kw: Any) -> None:
        if isinstance(db, sqlite3.Connection) or not isinstance(db, str | os.PathLike):
            raise TypeError("db must be a path")
        super().__init__(**kw)
        self._path = _as_path(db)

    def execute(self, arguments: Mapping[str, Any]) -> str:
        if arguments["database"] != self._path.name:
            raise ToolError("no such database")
        try:
            self._path.unlink()
        except FileNotFoundError as exc:
            raise ToolError("no such database") from exc
        for suffix in _SIDECARS:
            Path(f"{self._path}{suffix}").unlink(missing_ok=True)
        log.warning("database_deleted", database=self._path.name)
        return json.dumps({"deleted": self._path.name})
