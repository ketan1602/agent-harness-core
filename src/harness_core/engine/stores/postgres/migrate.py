"""Apply the additive SQL migrations. Every file is idempotent; all run on each call."""

from importlib import resources

from harness_core.logger import get_logger

from . import _pg

log = get_logger(__name__)
_LOCK_KEY = 7_204_001  # serialises concurrent migrators


def migration_files() -> list:
    """Every packaged migrations/*.sql, in name order."""
    folder = resources.files(__package__).joinpath("migrations")
    return sorted((f for f in folder.iterdir() if f.name.endswith(".sql")), key=lambda f: f.name)


def migrate(dsn: str) -> list[str]:
    """Run every migrations/*.sql in name order inside one transaction. Returns applied names."""
    files = migration_files()
    with _pg.connect(dsn) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_KEY,))
        for f in files:
            conn.execute(f.read_text())
            log.info("migration_applied", name=f.name)
    return [f.name for f in files]
