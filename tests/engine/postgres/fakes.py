"""A recording fake connection: lets the store's SQL and transaction logic run without a server.

These are test doubles, not measurements: they prove which statements the store sends, in which
order, on how many connections, and what it does with the rows or row counts it is given. They
say nothing about how a real server executes those statements.
"""

from dataclasses import dataclass, field


@dataclass
class Result:
    rowcount: int = 1
    rows: list = field(default_factory=list)

    @property
    def description(self):
        return [("col",)] if self.rows else None

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class FakeConn:
    def __init__(self, recorder: "Recorder") -> None:
        self.recorder, self.statements = recorder, []
        self.committed = self.rolled_back = False

    def execute(self, sql, params=None):
        self.statements.append((" ".join(sql.split()), params))
        return self.recorder.respond(sql, params)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.committed, self.rolled_back = exc_type is None, exc_type is not None
        return False


class Recorder:
    """`connect` is injected into the store. `when(fragment, result)` scripts a response."""

    def __init__(self) -> None:
        self.connections: list[FakeConn] = []
        self._rules: list[tuple[str, object]] = []

    def when(self, fragment: str, result) -> None:
        """Statements containing `fragment` get `result` (a Result, or an exception to raise)."""
        self._rules.append((fragment, result))

    def connect(self, dsn):
        conn = FakeConn(self)
        self.connections.append(conn)
        return conn

    def respond(self, sql, params):
        for fragment, result in self._rules:
            if fragment in sql:
                if isinstance(result, Exception):
                    raise result
                return result
        return Result()

    @property
    def last(self) -> FakeConn:
        return self.connections[-1]

    def sql(self, conn: FakeConn | None = None) -> list[str]:
        return [s for s, _ in (conn or self.last).statements]
