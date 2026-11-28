"""Run one local child process with a wall-clock timeout and a hard cap on captured output.
Output beyond the cap is read and discarded (never buffered), so a runaway producer costs
neither memory nor a stalled pipe."""

from __future__ import annotations

import os
import signal
import subprocess
import threading
from collections.abc import Mapping, Sequence

from harness_core.kernel.sandboxes.errors import SandboxTimeout, SandboxUnavailable
from harness_core.kernel.sandboxes.protocol import ExecResult


class _Sink:
    """Collects one pipe until the shared byte budget is spent, then keeps draining."""

    def __init__(self, budget: list[int], lock: threading.Lock) -> None:
        self.data, self.truncated, self._budget, self._lock = bytearray(), False, budget, lock

    def pump(self, pipe) -> None:
        while chunk := pipe.read1(65536):
            with self._lock:
                take = min(len(chunk), self._budget[0])
                self._budget[0] -= take
            self.data += chunk[:take]
            self.truncated = self.truncated or take < len(chunk)


def _feed(pipe, data: bytes) -> None:
    try:
        pipe.write(data)
        pipe.close()
    except (BrokenPipeError, OSError):
        pass  # the child exited early; its exit code reports the failure


def _kill(p: subprocess.Popen) -> None:
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        p.kill()


def run_capped(
    argv: Sequence[str],
    *,
    env: Mapping[str, str],
    timeout: float,
    max_bytes: int,
    stdin: bytes | None = None,
) -> ExecResult:
    try:
        p = subprocess.Popen(
            list(argv),
            env=dict(env),
            stdin=subprocess.DEVNULL if stdin is None else subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            start_new_session=True,
        )
    except OSError as exc:
        raise SandboxUnavailable(f"cannot run {argv[0]!r}: {type(exc).__name__}") from exc
    lock, budget = threading.Lock(), [max_bytes]
    sinks = (_Sink(budget, lock), _Sink(budget, lock))
    workers = [
        threading.Thread(target=s.pump, args=(pipe,), daemon=True)
        for s, pipe in zip(sinks, (p.stdout, p.stderr), strict=True)
    ]
    if stdin is not None:
        workers.append(threading.Thread(target=_feed, args=(p.stdin, stdin), daemon=True))
    for t in workers:
        t.start()
    try:
        code = p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill(p)
        p.wait()
        raise SandboxTimeout(f"call exceeded {timeout}s") from None
    finally:
        if p.poll() is None:
            _kill(p)  # an interrupt must not leave the child running
        for t in workers:
            t.join(timeout=2)
    out, err = sinks
    return ExecResult(code, bytes(out.data), bytes(err.data), out.truncated or err.truncated)
