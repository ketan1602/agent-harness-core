"""Structure of the SQL migrations, checked without a server.

A real server has not executed these files here. These tests check what can be checked from the
text: every statement is additive and re-runnable, files are ordered and packaged, and every
column the store reads or writes exists in a CREATE TABLE or ALTER TABLE ... ADD COLUMN.
"""

import re
from dataclasses import fields

import pytest

from harness_core.engine.models import Lease, Signal, Step, Timer, Wait
from harness_core.engine.stores.postgres import migration_files
from harness_core.engine.stores.postgres.codec import RUN_COLS

FILES = {f.name: f.read_text() for f in migration_files()}
ALLOWED = re.compile(
    r"^(CREATE OR REPLACE FUNCTION|CREATE TABLE IF NOT EXISTS|CREATE INDEX IF NOT EXISTS|"
    r"ALTER TABLE \w+ ADD COLUMN IF NOT EXISTS|DROP TRIGGER IF EXISTS|CREATE TRIGGER|"
    r"INSERT INTO)\b"
)
FORBIDDEN = re.compile(r"\b(DROP TABLE|DROP COLUMN|DROP INDEX|TRUNCATE|DELETE FROM|ALTER COLUMN)\b")


def strip_comments(sql: str) -> str:
    return "\n".join(line.split("--")[0] for line in sql.splitlines())


def split_statements(sql: str) -> list[str]:
    """Split on `;` outside dollar quotes (function bodies)."""
    out, buf, quoted = [], [], False
    for part in re.split(r"(\$\$|;)", strip_comments(sql)):
        if part == "$$":
            quoted = not quoted
        if part == ";" and not quoted:
            out.append("".join(buf).strip())
            buf = []
        else:
            buf.append(part)
    assert not quoted, "unbalanced $$"
    assert "".join(buf).strip() == "", "text after the last statement"
    return [s for s in out if s]


def table_columns() -> dict[str, set[str]]:
    cols: dict[str, set[str]] = {}
    text = " ".join(strip_comments(t) for t in FILES.values())
    for name, body in re.findall(r"CREATE TABLE IF NOT EXISTS (\w+) \((.*?)\);", text, re.DOTALL):
        depth, items, cur = 0, [], ""
        for ch in body:
            depth += (ch == "(") - (ch == ")")
            if ch == "," and depth == 0:
                items.append(cur)
                cur = ""
            else:
                cur += ch
        items.append(cur)
        cols[name] = {i.split()[0] for i in items if i.split()[0] not in ("UNIQUE", "PRIMARY")}
    for table, col in re.findall(r"ALTER TABLE (\w+) ADD COLUMN IF NOT EXISTS (\w+)", text):
        cols[table].add(col)
    return cols


def test_files_are_numbered_ordered_and_packaged():
    names = list(FILES)
    assert names == sorted(names)
    assert [n[:3] for n in names] == ["001", "002", "003", "004"]
    assert all(re.fullmatch(r"\d{3}_[a-z_]+\.sql", n) for n in names)


@pytest.mark.parametrize("name", sorted(FILES))
def test_every_statement_is_additive_and_rerunnable(name):
    statements = split_statements(FILES[name])
    assert statements
    for stmt in statements:
        assert ALLOWED.match(stmt), f"{name}: not an idempotent form: {stmt[:60]!r}"
        assert not FORBIDDEN.search(stmt), f"{name}: destructive: {stmt[:60]!r}"
        assert stmt.count("(") == stmt.count(")") and stmt.count("'") % 2 == 0


def test_every_trigger_is_dropped_if_exists_first():
    text = strip_comments(FILES["003_outbox_relay.sql"])
    for name in re.findall(r"CREATE TRIGGER (\w+)", text):
        assert text.index(f"DROP TRIGGER IF EXISTS {name} ") < text.index(f"CREATE TRIGGER {name} ")


def test_production_files_carry_no_test_clock_secret_or_host():
    joined = "\n".join(FILES.values()).lower()
    assert "clock_offset" in joined  # only in the comment that says the test clock never ships
    assert "create table if not exists clock_offset" not in joined
    for word in ("password", "secret", "bearer", "api_key", "http", "localhost", "changeme"):
        assert word not in strip_comments(joined)


@pytest.mark.parametrize(
    ("table", "wanted"),
    [
        ("runs", RUN_COLS),
        ("steps", [f.name for f in fields(Step)]),
        ("waits", [f.name for f in fields(Wait)]),
        ("signals", [f.name for f in fields(Signal)]),
        ("timers", [f.name for f in fields(Timer)]),
        ("leases", [f.name for f in fields(Lease)]),
    ],
)
def test_every_model_field_has_a_column(table, wanted):
    assert set(wanted) <= table_columns()[table]


def test_outbox_columns_and_claim_indexes_exist():
    assert {"outbox_id", "payload", "sent", "attempts", "next_at", "claimed_at", "dead"} <= (
        table_columns()["outbox"]
    )
    text = " ".join(FILES.values())
    for index in ("runs_claim_fresh_idx", "runs_claim_resumed_idx", "outbox_due_idx"):
        assert f"CREATE INDEX IF NOT EXISTS {index}" in text


def test_idempotency_constraints_the_store_relies_on_exist():
    text = " ".join(strip_comments(t) for t in FILES.values())
    assert "UNIQUE (owner, dedupe_key)" in text  # DuplicateRun mapping
    assert "PRIMARY KEY (run_id, seq)" in text  # step upsert target
    assert "PRIMARY KEY (run_id, signal_id)" in text  # signal idempotency
    assert "engine_now() RETURNS double precision" in text  # database clock
