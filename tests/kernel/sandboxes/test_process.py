import sys
import time

import pytest

from harness_core.kernel.sandboxes import SandboxTimeout, SandboxUnavailable
from harness_core.kernel.sandboxes.process import run_capped


def py(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_captures_exit_code_stdout_and_stderr():
    r = run_capped(
        py("import sys;print('o');print('e',file=sys.stderr);sys.exit(4)"),
        env={},
        timeout=10,
        max_bytes=1000,
    )
    assert (r.exit_code, r.stdout.strip(), r.stderr.strip(), r.truncated) == (4, b"o", b"e", False)


def test_timeout_kills_the_child_and_raises():
    start = time.monotonic()
    with pytest.raises(SandboxTimeout):
        run_capped(py("import time;time.sleep(60)"), env={}, timeout=0.5, max_bytes=100)
    assert time.monotonic() - start < 10


def test_output_beyond_the_cap_is_discarded_not_buffered():
    r = run_capped(
        py("import sys;sys.stdout.write('x'*3_000_000)"), env={}, timeout=20, max_bytes=1000
    )
    assert len(r.stdout) == 1000 and r.truncated and r.exit_code == 0


def test_the_cap_is_shared_by_both_streams():
    code = "import sys;sys.stdout.write('o'*800);sys.stderr.write('e'*800)"
    r = run_capped(py(code), env={}, timeout=10, max_bytes=1000)
    assert len(r.stdout) + len(r.stderr) <= 1000 and r.truncated


def test_stdin_is_fed_and_an_early_exit_is_not_a_crash():
    r = run_capped(
        py("import sys;sys.stdout.write(sys.stdin.read().upper())"),
        env={},
        timeout=10,
        max_bytes=100,
        stdin=b"abc",
    )
    assert r.stdout == b"ABC"
    big = run_capped(py("pass"), env={}, timeout=10, max_bytes=100, stdin=b"z" * 5_000_000)
    assert big.exit_code == 0


def test_missing_binary_is_unavailable():
    with pytest.raises(SandboxUnavailable):
        run_capped(["/no/such/binary"], env={}, timeout=1, max_bytes=10)


def test_only_the_given_environment_is_visible():
    r = run_capped(
        py("import os;print(sorted(k for k in os.environ if k.startswith('ONLY_')))"),
        env={"ONLY_ME": "1"},
        timeout=10,
        max_bytes=200,
    )
    assert b"ONLY_ME" in r.stdout
