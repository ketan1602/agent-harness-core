import os

import pytest

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.tools import EditFile, Grep, ListDir, ReadFile, Workspace, WriteFile


@pytest.fixture
def ws(tmp_path):
    root = tmp_path / "ws"
    (root / "pkg").mkdir(parents=True)
    (root / "a.txt").write_text("one\ntwo\nthree\n")
    (root / "pkg" / "m.py").write_text("def f():\n    return 1\n")
    return Workspace(root, max_read_bytes=100, max_write_bytes=50)


def test_read_whole_and_range(ws):
    assert ReadFile(ws).run({"path": "a.txt"}).content == "one\ntwo\nthree\n"
    assert ReadFile(ws).run({"path": "a.txt", "offset": 2, "limit": 1}).content == "two\n"


def test_invalid_arguments_never_reach_the_tool(ws):
    ran = []
    tool = ReadFile(ws)
    tool.execute = lambda a: ran.append(a) or ""
    bad_calls = (
        {},
        {"path": 3},
        {"path": "a", "extra": 1},
        {"path": "a", "offset": 0},
        {"path": "a", "limit": "2"},
        {"path": "a", "offset": True},
    )
    for bad in bad_calls:
        assert tool.run(bad).failed
    assert ran == []


@pytest.mark.parametrize(
    "path", ["../outside.txt", "pkg/../../outside.txt", "/etc/passwd", "", "a\x00b"]
)
def test_escaping_paths_rejected(ws, path):
    r = ReadFile(ws).run({"path": path})
    assert r.failed
    assert WriteFile(ws).run({"path": path, "content": "x"}).failed


def test_symlink_escapes_rejected(ws, tmp_path):
    (tmp_path / "secret.txt").write_text("top secret")
    (tmp_path / "outdir").mkdir()
    os.symlink(tmp_path / "secret.txt", ws.root / "link.txt")
    os.symlink(tmp_path / "outdir", ws.root / "linkdir")
    assert "escapes" in ReadFile(ws).run({"path": "link.txt"}).error
    assert WriteFile(ws).run({"path": "linkdir/new.txt", "content": "x"}).failed
    assert not (tmp_path / "outdir" / "new.txt").exists()
    assert ListDir(ws).run({"path": "linkdir"}).failed
    # grep skips the escaping link
    assert "top secret" not in Grep(ws).run({"pattern": "secret"}).content


def test_size_limits(ws):
    (ws.root / "big.txt").write_text("x" * 200)
    assert "too large" in ReadFile(ws).run({"path": "big.txt"}).error
    assert "too large" in WriteFile(ws).run({"path": "n.txt", "content": "y" * 60}).error
    assert not (ws.root / "n.txt").exists()


def test_output_truncated_and_marked(ws):
    r = ReadFile(ws, max_output=5).run({"path": "a.txt"})
    assert r.content.startswith("one\nt") and "[truncated: 9 more characters]" in r.content


def test_list_dir_and_grep(ws):
    assert ListDir(ws).run({}).content == "a.txt\npkg/"
    assert Grep(ws).run({"pattern": "return"}).content == "pkg/m.py:2:    return 1"
    assert Grep(ws).run({"pattern": "("}).failed


def test_write_and_edit_tiers_and_behaviour(ws):
    assert WriteFile.risk is RiskTier.REVERSIBLE_WRITE
    assert EditFile.risk is RiskTier.REVERSIBLE_WRITE
    assert not WriteFile(ws).run({"path": "d/new.txt", "content": "hi"}).failed
    assert (ws.root / "d" / "new.txt").read_text() == "hi"
    edit = EditFile(ws)
    assert not edit.run({"path": "a.txt", "old_string": "two", "new_string": "2"}).failed
    assert (ws.root / "a.txt").read_text() == "one\n2\nthree\n"
    assert "not found" in edit.run({"path": "a.txt", "old_string": "two", "new_string": "x"}).error
    (ws.root / "dup.txt").write_text("aa")
    assert "matches 2" in edit.run({"path": "dup.txt", "old_string": "a", "new_string": "b"}).error
    assert (ws.root / "dup.txt").read_text() == "aa"


def test_grep_rejects_nested_quantifiers(ws):
    assert Grep(ws).run({"pattern": "(a+)+$"}).failed
    assert Grep(ws).run({"pattern": "(.*)*x"}).failed
    assert not Grep(ws).run({"pattern": "(ab)+"}).failed


def test_grep_caps_files_scanned(ws, monkeypatch):
    from harness_core.kernel.tools import fs_read

    monkeypatch.setattr(fs_read, "MAX_FILES", 3)
    for i in range(10):
        (ws.root / f"f{i}.txt").write_text("needle\n")
    out = Grep(ws).run({"pattern": "needle"}).content
    assert 1 <= out.count("needle") <= 3 and "scan cap reached" in out


def test_grep_caps_bytes_scanned(ws, monkeypatch):
    from harness_core.kernel.tools import fs_read

    monkeypatch.setattr(fs_read, "MAX_BYTES", 20)
    for i in range(5):
        (ws.root / f"g{i}.txt").write_text("needle\n" * 2)
    assert "scan cap reached" in Grep(ws).run({"pattern": "needle"}).content


def test_grep_long_lines_truncated_before_match(ws):
    (ws.root / "long.txt").write_text("y" * 600 + "needle\n")
    assert "long.txt" not in Grep(ws).run({"pattern": "needle"}).content
