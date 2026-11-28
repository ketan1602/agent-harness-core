"""Child-process plumbing for the stdio transport: a scrubbed environment, a process group of its own and
termination that never leaves an orphan."""

from __future__ import annotations

import os
import re
import signal
import subprocess
from collections.abc import Mapping, Sequence

from harness_core.kernel.scrub import scrub_env

_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
GRACE_SECONDS = 1.0


def build_env(extra: Mapping[str, str] | None) -> dict[str, str]:
    """Allow-listed host names (see kernel.scrub) plus exactly the names the caller passed; the rest of
    the host environment never reaches the child."""
    env = scrub_env(os.environ)
    for name, value in (extra or {}).items():
        if not _NAME.match(name) or not isinstance(value, str) or "\x00" in value:
            raise ValueError("StdioTransport env names must be identifiers with string values")
        env[name] = value
    return env


def spawn(
    command: str, args: Sequence[str], env: Mapping[str, str] | None, cwd: str | None
) -> subprocess.Popen[bytes]:
    if not command or not isinstance(command, str):
        raise ValueError("StdioTransport requires the 'command' argument")
    return subprocess.Popen(
        [command, *args],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=build_env(env),
        cwd=cwd,
        start_new_session=True,
    )


def _signal_group(proc: subprocess.Popen[bytes], sig: int) -> None:
    try:
        os.killpg(proc.pid, sig)
    except ProcessLookupError:
        pass  # already gone: the goal state


def terminate(proc: subprocess.Popen[bytes]) -> None:
    """Close stdin, give the child a moment to leave, then terminate and finally kill its whole group,
    and always reap it. The reader thread owns and closes the stdout pipe."""
    if proc.stdin is not None and not proc.stdin.closed:
        try:
            proc.stdin.close()
        except OSError:
            pass  # the pipe is already broken; the signals below finish the job
    for sig in (None, signal.SIGTERM, signal.SIGKILL):
        if sig is not None:
            _signal_group(proc, sig)
        try:
            proc.wait(timeout=GRACE_SECONDS)
            break
        except subprocess.TimeoutExpired:
            continue
    _signal_group(
        proc, signal.SIGKILL
    )  # a grandchild that outlived the leader still holds the pipes
