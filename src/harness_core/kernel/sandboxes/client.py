"""SandboxClient: the kernel's `ToolSandbox` over any `SandboxProvider` (container isolation).

The container workspace is the single source of truth: task files are seeded once, on first use
(no .env, .git, .venv, symlinks) and never synced again. The wall-clock timeout, the output cap and
credential scrubbing live here, at the boundary. Commands run as argv (never through a shell) and
no host environment is forwarded. A failed or timed-out sandbox is closed and NOT recreated: its
workspace is gone, and every later call says so."""

from __future__ import annotations

import posixpath
import shlex
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from harness_core.kernel.sandboxes.errors import (
    SandboxError,
    SandboxFileError,
    SandboxLost,
    SandboxTimeout,
)
from harness_core.kernel.sandboxes.protocol import ExecResult, SandboxHandle, SandboxProvider
from harness_core.kernel.sandboxes.seed import seed_archive
from harness_core.kernel.sandboxes.workspace import InSandboxWorkspace
from harness_core.kernel.scrub import scrub_text
from harness_core.kernel.tools.local_sandbox import CommandResult
from harness_core.kernel.tools.workspace import check_rel
from harness_core.logger import get_logger

log = get_logger(__name__)
TIMEOUT_EXIT = 124
CONTAINER_ROOT = "/workspace"


class SandboxClient:
    def __init__(
        self,
        provider: SandboxProvider,
        root: str | Path,
        *,
        timeout: float = 120.0,
        max_output_bytes: int = 1_000_000,
        workdir: str = CONTAINER_ROOT,
        python: str = "python3",
        network: bool = False,
    ) -> None:
        self._provider, self._root = provider, Path(root).resolve()
        self._timeout, self._cap, self._workdir = timeout, max_output_bytes, workdir
        self._python, self._network = python, network
        self._lock, self._box, self._lost = threading.Lock(), None, False

    def _handle(self) -> SandboxHandle:
        with self._lock:  # lazy and once: a denied or never-run command costs no container
            if self._lost:
                raise SandboxLost(
                    "sandbox was closed after a failure or timeout; "
                    "its workspace is lost and is not recreated"
                )
            if self._box is None:
                box = self._provider.create(network=self._network)
                self._box = box
                self._seed(box)
            return self._box

    def _seed(self, box: SandboxHandle) -> None:
        try:
            box.put_archive(self._workdir, seed_archive(self._root))
        except Exception as exc:
            log.error("sandbox_seed_failed", error=type(exc).__name__)
            self._drop()  # lock already held by the caller; _drop does not take it
            raise

    def _drop(self) -> None:
        box, self._box, self._lost = self._box, None, True
        if box is not None:
            box.close()

    def _call(self, fn: Callable[[SandboxHandle], Any]) -> Any:
        box = self._handle()
        try:
            return fn(box)
        except SandboxFileError:
            raise  # a refused file operation; the sandbox is healthy
        except Exception as exc:
            log.error("sandbox_failed", error=type(exc).__name__)
            try:
                self.close()  # a failed container is never reused
            except SandboxError as close_exc:
                log.error("sandbox_close_failed", error=type(close_exc).__name__)
            raise

    def _text(self, data: bytes, budget: int) -> str:
        return scrub_text(data[:budget].decode("utf-8", "replace"))

    def _result(self, res: ExecResult) -> CommandResult:
        out = self._text(res.stdout, self._cap)
        err = self._text(res.stderr, max(self._cap - len(res.stdout[: self._cap]), 0))
        if res.truncated or len(res.stdout) + len(res.stderr) > self._cap:
            log.warning("sandbox_output_overflow", cap=self._cap)
            err += f"\n[truncated: output exceeded {self._cap} bytes]"
        return CommandResult(res.exit_code, out, err)

    def _exec(self, argv: list[str]) -> CommandResult:
        def run(box: SandboxHandle) -> ExecResult:
            return box.exec(
                argv, cwd=self._workdir, timeout=self._timeout, max_output_bytes=self._cap
            )

        try:
            return self._result(self._call(run))
        except SandboxTimeout:
            log.warning("sandbox_timeout", seconds=self._timeout)
            return CommandResult(
                TIMEOUT_EXIT, "", f"timed out after {self._timeout}s; sandbox closed"
            )

    def run_command(self, cmd: str) -> CommandResult:
        argv = shlex.split(cmd)
        if not argv:
            return CommandResult(127, "", "empty command")
        return self._exec(argv)

    def run_code(self, code: str) -> CommandResult:
        return self._exec([self._python, "-c", code])

    def _path(self, path: str) -> str:
        return posixpath.join(self._workdir, check_rel(path))

    def upload_file(self, path: str, content: bytes) -> None:
        target = self._path(path)
        self._call(lambda box: box.put_file(target, content))

    def read_file(self, path: str) -> bytes:
        target = self._path(path)
        return self._call(lambda box: box.get_file(target, self._cap))

    def workspace(self) -> InSandboxWorkspace:
        return InSandboxWorkspace(self, python=self._python)

    def close(self) -> None:
        with self._lock:
            self._drop()
