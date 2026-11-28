"""Structural contracts for execution backends. A provider creates isolated sandboxes; a handle is
one live sandbox. Docker is one provider; remote or orchestrated providers satisfy the same
shape, and `SandboxClient` works with any of them."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class ExecResult:
    exit_code: int
    stdout: bytes = b""
    stderr: bytes = b""
    truncated: bool = False  # output beyond the cap was read and discarded


@runtime_checkable
class SandboxHandle(Protocol):
    """One live sandbox. Every method must honour its own limits; none may block forever.

    exec: run argv directly (no shell) and enforce `timeout` seconds, raising SandboxTimeout.
    put_archive: extract a tar stream below the directory `dest`.
    put_file / get_file: write or read one file by absolute in-sandbox path; a refused operation
    raises SandboxFileError, a broken sandbox raises another SandboxError.
    close: remove the sandbox; idempotent."""

    def exec(
        self, argv: Sequence[str], *, cwd: str | None, timeout: float, max_output_bytes: int
    ) -> ExecResult: ...
    def put_archive(self, dest: str, data: bytes) -> None: ...
    def put_file(self, path: str, content: bytes) -> None: ...
    def get_file(self, path: str, max_bytes: int) -> bytes: ...
    def close(self) -> None: ...


@runtime_checkable
class SandboxProvider(Protocol):
    """Creates sandboxes. `network` is an explicit opt-in; the default is no network."""

    def create(self, *, network: bool = False) -> SandboxHandle: ...
