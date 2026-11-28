"""Lazy access to psycopg (optional extra `postgres`): importing this package never needs it."""

from types import ModuleType


def load_psycopg() -> ModuleType:
    """Return the psycopg module, or fail with an actionable message when it is absent."""
    try:
        import psycopg
    except ImportError as exc:
        raise ImportError(
            "psycopg is required by the Postgres store: pip install 'agent-harness-core[postgres]'"
        ) from exc
    return psycopg


def connect(dsn: str):
    """Open a connection whose context manager commits on success and rolls back on error."""
    psycopg = load_psycopg()
    from psycopg.rows import dict_row

    return psycopg.connect(dsn, row_factory=dict_row)


def unique_violation() -> type[Exception]:
    return load_psycopg().errors.UniqueViolation


def jsonb(value):
    load_psycopg()
    from psycopg.types.json import Jsonb

    return Jsonb(value)
