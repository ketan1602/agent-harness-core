"""SQL and tool-name hardline tables, including casing, whitespace, comment and quoting evasions."""

import pytest

from harness_core.kernel.policy import Hardline

from .helpers import SQL, Probe, named, sql

DB, SCHEMA = "sql.drop_database", "sql.drop_schema"
SQL_HITS = [
    ("DROP DATABASE x", DB),
    ("drop database x", DB),
    ("DrOp DaTaBaSe x", DB),
    ("  DROP \t DATABASE\n\nx  ", DB),
    ("DROP DATABASE x;", DB),
    ("DROP DATABASE IF EXISTS x", DB),
    ('DROP DATABASE "x"', DB),
    ("DROP DATABASE `x`", DB),
    ("DROP KEYSPACE x", DB),
    ("DROP SCHEMA x", SCHEMA),
    ("drop schema if exists x cascade", SCHEMA),
    ("DROP /* c */ DATABASE x", DB),
    ("/* lead */ DROP DATABASE x", DB),
    ("-- note\nDROP DATABASE x", DB),
    ("/*!50000 DROP DATABASE x */", DB),
    ("SELECT 1; DROP DATABASE x", DB),
    ("SELECT 1; DROP TABLE t; DROP SCHEMA s;", SCHEMA),
    ("DELETE FROM t WHERE a = 1; DROP DATABASE x", DB),
    ("SELECT 'it''s'; DROP DATABASE x", DB),
    ("SELECT 'a\\''; DROP DATABASE x; --'", DB),
    ("SELECT 1 -- x\n; DROP DATABASE x", DB),
    ("EXECUTE IMMEDIATE 'DROP DATABASE x'", "sql.dynamic_drop"),
    ("PREPARE s FROM 'drop schema x'", "sql.dynamic_drop"),
]
NAME_HITS = [
    "delete_database",
    "drop_database",
    "wipe_database",
    "destroy_database",
    "DELETE_DATABASE",
    "Delete-Database",
    "delete-database",
    "deleteDatabase",
    "DropDatabase",
    "functions.delete_database",
    "functions.Drop-Database",
    "mcp__db__wipe_database",
    "ns.destroy_database",
    "delete__database",
]


@pytest.mark.parametrize(("statement", "rule"), SQL_HITS)
def test_sql_hardline(statement, rule):
    hit = Hardline().check(sql(statement), SQL)
    assert hit is not None and hit.rule_id == rule


@pytest.mark.parametrize("statements", [["SELECT 1", "DROP DATABASE x"], ["DROP DATABASE x"]])
def test_sql_statement_list_is_scanned(statements):
    from harness_core.kernel.contracts import ToolCall

    call = ToolCall(id="c", name="q", arguments={"statements": statements})
    assert Hardline().check(call, SQL) is not None


@pytest.mark.parametrize("name", NAME_HITS)
def test_tool_name_hardline_even_without_a_surface(name):
    hit = Hardline().check(named(name), Probe(name))
    assert hit is not None and hit.rule_id == "tool.delete_database"


def test_tool_name_hardline_for_an_unregistered_tool():
    assert Hardline().check(named("delete_database"), None) is not None


def test_sql_inferred_from_sql_key_without_a_tool():
    assert Hardline().check(sql("DROP DATABASE x")) is not None
