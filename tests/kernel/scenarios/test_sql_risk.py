"""SQL statement classification, including the tricky forms."""

import pytest

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.scenarios import RunSql, classify_sql

R, W, I = RiskTier.READ, RiskTier.REVERSIBLE_WRITE, RiskTier.IRREVERSIBLE_WRITE

CASES = [
    # reads
    ("SELECT * FROM t", R),
    ("select 1", R),
    ("  \n select a from t where b = 1;  ", R),
    ("-- note\nSELECT 1", R),
    ("/* c */ /* d */ SELECT 1", R),
    ("EXPLAIN QUERY PLAN SELECT 1", R),
    ("PRAGMA table_info(t)", R),
    ("pragma main.table_info('t')", R),
    ("PRAGMA integrity_check", R),
    ("WITH c AS (SELECT 1) SELECT * FROM c", R),
    ("SELECT 'DROP TABLE t'", R),
    ('SELECT "delete" FROM t', R),
    ("SELECT 'a;b'", R),
    # reversible writes
    ("INSERT INTO t(a) VALUES (1)", W),
    ("insert into t values (?)", W),
    ("INSERT INTO t SELECT * FROM u", W),
    ("UPDATE t SET a = 1 WHERE id = 2", W),
    ("update t set a=1 where id=2", W),
    ("DELETE FROM t WHERE id = 1", W),
    ("/* x */ delete from t where id = 1", W),
    ("-- x\n DELETE FROM t WHERE id = 1", W),
    ("DELETE FROM t WHERE id IN (SELECT id FROM u)", W),
    ("delete from t where 1=1", W),  # still a WHERE: documented limit of the classifier
    ("WITH c AS (SELECT 1) DELETE FROM t WHERE id IN (SELECT * FROM c)", W),
    # irreversible
    ("DELETE FROM t", I),
    ("delete from t;", I),
    ("UPDATE t SET a = 1", I),
    ("UPDATE t SET a = (SELECT b FROM u WHERE u.id = 1)", I),  # WHERE only inside a subselect
    ("DELETE FROM t RETURNING *", I),
    ("DELETE FROM 'where'", I),
    ("DELETE FROM t -- WHERE id = 1", I),
    ("DELETE FROM t /* WHERE id = 1 */", I),
    ("DROP TABLE t", I),
    ("drop table if exists t", I),
    ("DROP INDEX i", I),
    ("TRUNCATE TABLE t", I),
    ("ALTER TABLE t ADD COLUMN c", I),
    ("REPLACE INTO t VALUES (1)", I),
    ("INSERT OR REPLACE INTO t VALUES (1)", I),
    ("CREATE TABLE x(a)", I),
    ("ATTACH DATABASE 'x' AS y", I),
    ("VACUUM", I),
    ("PRAGMA writable_schema = 1", I),
    ("PRAGMA user_version = 5", I),
    ("PRAGMA page_size(8192)", I),
    ("PRAGMA", I),
    ("WITH c AS (SELECT 1) DROP TABLE t", I),
    ("WITH c AS (SELECT 1)", I),
    ("WITH c AS (SELECT 1) DELETE FROM t", I),
    # multi statement, empty, unparsable
    ("SELECT 1; DROP TABLE t", I),
    ("SELECT 1; SELECT 2", I),
    ("SELECT 1;;", R),
    ("", I),
    ("   ", I),
    ("-- only a comment", I),
    (";", I),
    ("SELECT 'unterminated", I),
    ('SELECT "unterminated', I),
    ("SELECT 1 /* unterminated", I),
    ("SELECT (1", I),
    ("SELECT 1)", I),
    ("SELECT (1; 2)", I),
    ("(SELECT 1)", I),
    ("DELETE FROM t WHERE id = 1; DELETE FROM t", I),
]


@pytest.mark.parametrize(("sql", "tier"), CASES, ids=[c[0][:40] for c in CASES])
def test_classification(sql, tier):
    assert classify_sql(sql) is tier


@pytest.mark.parametrize("value", [None, 5, b"select 1", ["select 1"], {"a": 1}])
def test_non_string_statements_are_irreversible(value):
    assert classify_sql(value) is I


def test_risk_for_reads_the_sql_argument_and_fails_closed():
    tool = RunSql("/nonexistent/never-opened.db")
    assert tool.risk_for({"sql": "select 1"}) is R
    assert tool.risk_for({"sql": "delete from t"}) is I
    assert tool.risk_for({}) is I
    assert tool.risk_for({"sql": None}) is I


def test_surface_is_declared_sql():
    assert RunSql.surface == "sql" and RunSql.name == "run_sql"
