"""Importing the engine never needs the optional extras; the Postgres store needs psycopg only on use."""

import subprocess
import sys

BLOCKER = """
import sys
BLOCKED = {blocked!r}
class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in BLOCKED:
            raise ImportError("blocked: " + name)
sys.meta_path.insert(0, Block())
"""


def _run(blocked: set[str], body: str) -> subprocess.CompletedProcess:
    code = BLOCKER.format(blocked=sorted(blocked)) + body
    return subprocess.run(
        [sys.executable, "-I", "-c", code], check=False, capture_output=True, text=True, timeout=60
    )


def test_engine_imports_without_any_optional_extra():
    extras = {"psycopg", "psycopg_binary", "fastapi", "prometheus_client", "jwt", "starlette"}
    body = (
        "import harness_core.engine, harness_core.engine.testkit, harness_core.engine.worker\n"
        "import harness_core.engine.triggers, harness_core.engine.wiring\n"
        "loaded = {m.split('.')[0] for m in sys.modules}\n"
        f"assert not (loaded & set({sorted(extras)!r})), loaded\n"
        "print('ok')"
    )
    done = _run(extras, body)
    assert done.returncode == 0 and "ok" in done.stdout, done.stderr


def test_postgres_package_imports_and_fails_clearly_only_when_a_connection_is_needed():
    body = (
        "import harness_core.engine.stores.postgres as pg\n"
        "store = pg.PostgresStore('placeholder-dsn')\n"
        "try:\n"
        "    store.ping()\n"
        "except ImportError as exc:\n"
        "    assert 'agent-harness-core[postgres]' in str(exc), exc\n"
        "    print('ok')\n"
    )
    done = _run({"psycopg"}, body)
    assert done.returncode == 0 and "ok" in done.stdout, done.stderr


def test_api_package_needs_its_extra_and_says_so_by_import_error():
    done = _run({"fastapi"}, "import harness_core.engine.api\n")
    assert done.returncode != 0 and "ImportError" in done.stderr
