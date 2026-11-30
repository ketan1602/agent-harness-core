"""run_sql execution: parameters, caps, refusals, injection, file and connection modes."""

import json
import sqlite3

import pytest

from harness_core.kernel.scenarios import RunSql


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "shop.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, name TEXT)")
    con.executemany("INSERT INTO users(name) VALUES (?)", [("ann",), ("bob",), ("cy",)])
    con.commit()
    con.close()
    return path


def rows(path):
    con = sqlite3.connect(path)
    try:
        return con.execute("SELECT id, name FROM users ORDER BY id").fetchall()
    finally:
        con.close()


def out(res):
    assert not res.failed, res.error
    return json.loads(res.content)


def test_select_returns_columns_and_rows(db_path):
    got = out(RunSql(db_path).run({"sql": "SELECT id, name FROM users ORDER BY id"}))
    assert got["columns"] == ["id", "name"] and got["rows"][0] == [1, "ann"]
    assert got["row_count"] == 3 and got["truncated"] is False


def test_write_persists_and_reports_rows_affected(db_path):
    tool = RunSql(db_path)
    assert out(tool.run({"sql": "UPDATE users SET name = 'z' WHERE id = 1"})) == {
        "rows_affected": 1
    }
    assert rows(db_path)[0] == (1, "z")


def test_parameters_are_bound(db_path):
    tool = RunSql(db_path)
    got = out(tool.run({"sql": "SELECT name FROM users WHERE id = ?", "params": [2]}))
    assert got["rows"] == [["bob"]]
    out(tool.run({"sql": "INSERT INTO users(name) VALUES (?)", "params": ["dee"]}))
    assert rows(db_path)[-1][1] == "dee"


def test_params_cannot_inject_sql(db_path):
    tool = RunSql(db_path)
    evil = "x'); DROP TABLE users; --"
    out(tool.run({"sql": "INSERT INTO users(name) VALUES (?)", "params": [evil]}))
    got = out(tool.run({"sql": "SELECT name FROM users WHERE name = ?", "params": [evil]}))
    assert got["rows"] == [[evil]] and len(rows(db_path)) == 4
    got = out(tool.run({"sql": "SELECT name FROM users WHERE id = ?", "params": ["1 OR 1=1"]}))
    assert got["rows"] == []


@pytest.mark.parametrize("params", [[[1]], [{"a": 1}], [b"x"], [object()]])
def test_unsupported_param_types_are_refused(db_path, params):
    res = RunSql(db_path).run({"sql": "SELECT ?", "params": params})
    assert res.failed and "params" in res.error


def test_wrong_param_count_is_an_error_result(db_path):
    res = RunSql(db_path).run({"sql": "SELECT ?, ?", "params": [1]})
    assert res.failed and "sql error" in res.error


@pytest.mark.parametrize(
    "sql",
    ["SELECT 1; DROP TABLE users", "SELECT 1; SELECT 2", "DELETE FROM users;DELETE FROM users"],
)
def test_multiple_statements_are_refused_and_nothing_runs(db_path, sql):
    res = RunSql(db_path).run({"sql": sql})
    assert res.failed and "exactly one statement" in res.error and len(rows(db_path)) == 3


@pytest.mark.parametrize("sql", ["", "   ", "-- nothing", "SELECT 'oops", "SELECT (1"])
def test_empty_or_unparsable_is_refused(db_path, sql):
    res = RunSql(db_path).run({"sql": sql})
    assert res.failed
    assert "refused" in res.error or "invalid arguments" in res.error


def test_trailing_semicolon_is_one_statement(db_path):
    assert out(RunSql(db_path).run({"sql": "SELECT 1;"}))["rows"] == [[1]]


def test_rows_and_cells_are_capped(db_path):
    tool = RunSql(db_path, max_rows=2, max_cell=5)
    out(tool.run({"sql": "INSERT INTO users(name) VALUES (?)", "params": ["long" * 50]}))
    got = out(tool.run({"sql": "SELECT name FROM users ORDER BY id DESC"}))
    assert len(got["rows"]) == 2 and got["row_count"] == 4 and got["truncated"] is True
    assert got["rows"][0][0].startswith("longl") and "truncated" in got["rows"][0][0]


def test_blob_cells_are_summarised(db_path):
    got = out(RunSql(db_path).run({"sql": "SELECT x'00ff'"}))
    assert got["rows"] == [["<2 bytes>"]]


def test_sql_errors_become_error_results(db_path):
    res = RunSql(db_path).run({"sql": "SELECT * FROM missing"})
    assert res.failed and "sql error" in res.error and "no such table" in res.error


def test_missing_database_is_an_error_and_is_not_created(tmp_path):
    path = tmp_path / "absent.db"
    res = RunSql(path).run({"sql": "SELECT 1"})
    assert res.failed and "cannot open database" in res.error and not path.exists()


def test_a_connection_is_used_as_given_and_left_open():
    con = sqlite3.connect(":memory:")
    tool = RunSql(con)
    out(tool.run({"sql": "CREATE TABLE a(x)"}))
    out(tool.run({"sql": "INSERT INTO a VALUES (?)", "params": [7]}))
    assert out(tool.run({"sql": "SELECT x FROM a"}))["rows"] == [[7]]
    con.execute("SELECT 1")  # still open


@pytest.mark.parametrize("bad", [None, 5, b"x", ["a"]])
def test_db_must_be_a_path_or_connection(bad):
    with pytest.raises(TypeError):
        RunSql(bad)


def test_schema_and_description():
    tool = RunSql("/nonexistent/x.db", max_rows=7)
    assert (
        tool.parameters["required"] == ["sql"] and tool.parameters["additionalProperties"] is False
    )
    assert "7 rows" in tool.description and "{rows}" not in tool.description
    assert "missing required argument 'sql'" in tool.run({}).error
    assert "unexpected argument" in tool.run({"sql": "select 1", "x": 1}).error
