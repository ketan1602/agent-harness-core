"""UnsafeLocalSandbox (config name unsafe-local-for-tests; LocalSandbox is a backward-compatible
alias): TESTS ONLY, host subprocess with no isolation. argv only (shlex-split, shell=False),
cwd = workspace root, allow-listed environment, wall-clock timeout. Not isolation: production runs
use an isolating implementation of the same ToolSandbox protocol."""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
import sys
import threading
import time
import warnings
from dataclasses import dataclass
from pathlib import Path

from harness_core.kernel.scrub import scrub_env
from harness_core.kernel.tools.workspace import Workspace
from harness_core.logger import get_logger

log = get_logger(__name__)
_LOCK = threading.Lock()


@dataclass(frozen=True)
class CommandResult:
    exit_code: int
    stdout: str = ""
    stderr: str = ""


class _Capped:
    """Reads one pipe into memory until the shared budget is spent, then flags overflow."""

    def __init__(self, budget: list[int], overflow: threading.Event) -> None:
        self.data, self._budget, self._overflow = bytearray(), budget, overflow

    def pump(self, pipe) -> None:
        while chunk := pipe.read1(65536):
            with _LOCK:
                take = min(len(chunk), self._budget[0])
                self._budget[0] -= take
            self.data += chunk[:take]
            if take < len(chunk):
                self._overflow.set()
                return


def _kill(p: subprocess.Popen) -> None:
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        p.kill()


class UnsafeLocalSandbox:
    def __init__(
        self, root: str | Path, timeout: float = 30.0, max_output_bytes: int = 1_000_000
    ) -> None:
        warnings.warn(
            "UnsafeLocalSandbox is deprecated and will be removed in 4.0.0; use the aihub-sandbox "
            "MCP provider (aihub-harness-provider), or harness_core.testing.fake_sandbox in tests",
            DeprecationWarning,
            stacklevel=2,
        )
        self._ws, self._timeout, self._cap = Workspace(root), timeout, max_output_bytes

    def _spawn(self, argv: list[str]) -> subprocess.Popen:
        return subprocess.Popen(
            argv,
            cwd=self._ws.root,
            env=scrub_env(os.environ),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            start_new_session=True,
        )

    def _wait(self, p: subprocess.Popen, overflow: threading.Event) -> bool:
        """Block until exit, overflow or the deadline; True when the deadline passed."""
        deadline = time.monotonic() + self._timeout
        while p.poll() is None and not overflow.is_set():
            if time.monotonic() > deadline:
                return True
            time.sleep(0.01)
        return False

    def _result(self, p, program, out, err, timed_out, overflow) -> CommandResult:
        if timed_out:
            log.warning("sandbox_timeout", seconds=self._timeout, program=program)
            return CommandResult(124, out, err + f"timed out after {self._timeout}s")
        if overflow.is_set():
            log.warning("sandbox_output_overflow", cap=self._cap, program=program)
            return CommandResult(137, out, err + f"\n[killed: output exceeded {self._cap} bytes]")
        return CommandResult(p.returncode, out, err)

    def run_command(self, cmd: str) -> CommandResult:
        argv = shlex.split(cmd)
        try:
            p = self._spawn(argv)
        except OSError as exc:
            return CommandResult(127, stderr=f"cannot run {argv[0]}: {type(exc).__name__}")
        overflow, budget = threading.Event(), [self._cap]
        outs = (_Capped(budget, overflow), _Capped(budget, overflow))
        pipes = (p.stdout, p.stderr)
        threads = [
            threading.Thread(target=o.pump, args=(pipe,), daemon=True)
            for o, pipe in zip(outs, pipes, strict=True)
        ]
        for t in threads:
            t.start()
        timed_out = self._wait(p, overflow)
        if p.poll() is None:
            _kill(p)
        p.wait()
        for t in threads:
            t.join(timeout=2)
        out, err = (bytes(o.data).decode("utf-8", "replace") for o in outs)
        return self._result(p, argv[0], out, err, timed_out, overflow)

    def run_code(self, code: str) -> CommandResult:
        return self.run_command(shlex.join([sys.executable, "-c", code]))

    def upload_file(self, path: str, content: bytes) -> None:
        target = self._ws.resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    def read_file(self, path: str) -> bytes:
        return self._ws.resolve(path).read_bytes()

    def workspace(self) -> Workspace:
        return self._ws

    def close(self) -> None:
        return None


LocalSandbox = UnsafeLocalSandbox  # backward-compatible name
