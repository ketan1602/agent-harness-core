"""In-process doubles. They exercise logic only; they are not measurements."""

from __future__ import annotations

import shlex
import subprocess
import sys
import threading
import time
from pathlib import Path

from harness_core.kernel.sandboxes import ExecResult
from harness_core.kernel.tools.local_sandbox import CommandResult


class FakeHandle:
    def __init__(self, on_exec=None) -> None:
        self.on_exec = on_exec or (lambda argv: ExecResult(0, b"ok"))
        self.closed, self.execs, self.puts, self.archives = 0, [], [], []
        self.files: dict[str, bytes] = {}

    def exec(self, argv, *, cwd, timeout, max_output_bytes):
        self.execs.append((list(argv), cwd, timeout, max_output_bytes))
        return self.on_exec(argv)

    def put_archive(self, dest, data):
        self.archives.append((dest, data))

    def put_file(self, path, content):
        self.puts.append((path, content))
        self.files[path] = content

    def get_file(self, path, max_bytes):
        return self.files[path]

    def close(self):
        self.closed += 1


class FakeProvider:
    def __init__(self, on_exec=None, delay: float = 0.0) -> None:
        self.on_exec, self.delay, self.handles = on_exec, delay, []
        self.networks: list[bool] = []
        self._lock = threading.Lock()

    def create(self, *, network: bool = False):
        time.sleep(self.delay)
        with self._lock:
            self.networks.append(network)
            self.handles.append(FakeHandle(self.on_exec))
            return self.handles[-1]


class DirSandbox:
    """A ToolSandbox over a host directory that really runs the commands it is given (argv, no
    shell), so the fixed workspace scripts execute for real. `python3` maps to this interpreter."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def run_command(self, cmd: str):
        argv = shlex.split(cmd)
        argv[0] = sys.executable if argv[0] == "python3" else argv[0]
        p = subprocess.run(argv, cwd=self.root, capture_output=True, text=True, check=False)
        return CommandResult(p.returncode, p.stdout, p.stderr)

    def run_code(self, code: str):
        return self.run_command(shlex.join(["python3", "-c", code]))

    def upload_file(self, path: str, content: bytes) -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    def read_file(self, path: str) -> bytes:
        return (self.root / path).read_bytes()

    def close(self) -> None:
        return None
