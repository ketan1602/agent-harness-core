import os
import re
import threading

import pytest

from harness_core.kernel.memory import MEMORY, USER, MemoryFiles
from harness_core.kernel.tools import ToolError

FAKE_KEY = "sk-" + "A1b2C3d4E5f6G7h8"


def make(tmp_path, **kw):
    return MemoryFiles(tmp_path / "mem", clock=lambda: 1_700_000_000.0, **kw)


def test_round_trip_and_on_disk_format(tmp_path):
    files = make(tmp_path)
    assert files.read(MEMORY) == "" and files.entries(MEMORY) == []
    assert files.append(MEMORY, "prefers   tabs\nover spaces") is True
    line = (tmp_path / "mem" / "MEMORY.md").read_text()
    assert re.fullmatch(r"2023-11-14T22:13:20Z \| prefers tabs over spaces\n", line)
    [entry] = files.entries(MEMORY)
    assert (entry.ts, entry.text) == ("2023-11-14T22:13:20Z", "prefers tabs over spaces")
    files.append(USER, "name is Sam")
    assert files.read(USER).endswith("| name is Sam\n") and "Sam" not in files.read(MEMORY)


def test_identical_entry_is_idempotent(tmp_path):
    files = make(tmp_path)
    assert files.append(MEMORY, "fact one") and not files.append(MEMORY, "fact  one")
    assert len(files.entries(MEMORY)) == 1


def test_over_cap_is_a_loud_refusal_and_leaves_file_intact(tmp_path):
    files = make(tmp_path, max_chars=100)
    files.append(MEMORY, "a" * 40)
    before = files.read(MEMORY)
    with pytest.raises(ToolError, match="full"):
        files.append(MEMORY, "b" * 80)
    with pytest.raises(ToolError, match="full"):
        files.replace(MEMORY, "c" * 200)
    assert files.read(MEMORY) == before


def test_replace_keeps_backup_and_dedupes(tmp_path):
    files = make(tmp_path)
    files.append(MEMORY, "old note")
    old = files.read(MEMORY)
    assert files.replace(MEMORY, "new a\nnew b\n\nnew a") == 2
    assert [e.text for e in files.entries(MEMORY)] == ["new a", "new b"]
    assert (tmp_path / "mem" / "MEMORY.md.bak").read_text() == old
    keep = "2020-01-01T00:00:00Z | stamped"
    files.replace(MEMORY, keep)
    assert files.entries(MEMORY)[0].ts == "2020-01-01T00:00:00Z"


def test_empty_entry_refused(tmp_path):
    with pytest.raises(ToolError):
        make(tmp_path).append(MEMORY, " \n\t ")


def test_secrets_never_reach_disk_on_any_write_path(tmp_path):
    files = make(tmp_path)
    files.append(MEMORY, f"key is {FAKE_KEY}")
    files.append(USER, "password: hunter2hunter2")
    files.replace(MEMORY, f"Bearer abcdefghijklmnop and {FAKE_KEY}")
    for p in (tmp_path / "mem").iterdir():
        text = p.read_text()
        assert FAKE_KEY not in text and "hunter2" not in text and "abcdefghijklmnop" not in text
    assert "[REDACTED]" in files.read(MEMORY)


@pytest.mark.parametrize("name", ["../MEMORY.md", "/etc/passwd", "sub/MEMORY.md", "memory.md", ""])
def test_only_the_two_known_names_are_accepted(tmp_path, name):
    files = make(tmp_path)
    for op in (lambda: files.read(name), lambda: files.append(name, "x")):
        with pytest.raises(ToolError, match="unknown memory file"):
            op()


def test_symlinked_memory_file_is_refused(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("secret data")
    files = make(tmp_path)
    files.append(USER, "seed")
    os.symlink(outside, tmp_path / "mem" / "MEMORY.md")
    with pytest.raises(ToolError, match="regular file"):
        files.read(MEMORY)
    with pytest.raises(ToolError, match="regular file"):
        files.append(MEMORY, "x")
    assert outside.read_text() == "secret data"


def test_symlinked_backup_is_refused(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("keep")
    files = make(tmp_path)
    files.append(MEMORY, "one")
    os.symlink(outside, tmp_path / "mem" / "MEMORY.md.bak")
    with pytest.raises(ToolError):
        files.replace(MEMORY, "two")
    assert outside.read_text() == "keep"


def test_concurrent_writers_lose_nothing_and_never_tear(tmp_path):
    root = tmp_path / "mem"
    a, b = MemoryFiles(root, max_chars=100_000), MemoryFiles(root, max_chars=100_000)
    errors = []

    def writer(files, tag):
        try:
            for i in range(25):
                files.append(MEMORY, f"{tag}-{i} " + "x" * 50)
        except Exception as exc:  # noqa: BLE001 - surfaced by the assertion below
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(a if i % 2 else b, f"t{i}")) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    texts = [e.text for e in a.entries(MEMORY)]
    assert len(texts) == 200 and len(set(texts)) == 200
    assert all(e.ts for e in a.entries(MEMORY))
    assert not list(root.glob("*.tmp"))
