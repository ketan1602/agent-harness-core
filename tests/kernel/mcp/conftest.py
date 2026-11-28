"""Fixtures: real servers (official SDK over stdio and streamable HTTP, plus hand-written ones) run as
child processes that the tests start and stop. Loopback only; no other network."""

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import structlog

SERVERS = Path(__file__).parent / "servers"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_listening(port: int, proc: subprocess.Popen) -> None:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError("test server exited before listening")
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("test server did not start")


class HttpServer:
    def __init__(self, url: str, logfile: Path, proc: subprocess.Popen) -> None:
        self.url, self.logfile, self.proc = url, logfile, proc

    def requests(self) -> list[dict]:
        if not self.logfile.exists():
            return []
        return [json.loads(line) for line in self.logfile.read_text().splitlines()]


@pytest.fixture
def sdk():
    pytest.importorskip("mcp")
    return SERVERS / "sdk_server.py"


@pytest.fixture
def stdio_args(sdk):
    return {"command": sys.executable, "args": [str(sdk), "stdio"]}


@pytest.fixture
def http_server(sdk, tmp_path):
    """Factory: http_server(mode='sse'|'json', token=None) -> HttpServer. Stopped at teardown."""
    started: list[subprocess.Popen] = []

    def start(mode: str = "sse", token: str | None = None) -> HttpServer:
        port = free_port()
        logfile = tmp_path / f"http-{port}.log"
        env = dict(os.environ, HARNESS_TEST_EXPECT_TOKEN=token or "")
        cmd = [sys.executable, str(sdk), "http", str(port), mode, str(logfile)]
        proc = subprocess.Popen(cmd, env=env, stderr=subprocess.DEVNULL)
        started.append(proc)
        wait_listening(port, proc)
        return HttpServer(f"http://127.0.0.1:{port}/mcp", logfile, proc)

    yield start
    for proc in started:
        proc.terminate()
        proc.wait(timeout=10)


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@pytest.fixture
def logs():
    """Captured structlog events (as dicts) for the duration of a test."""
    with structlog.testing.capture_logs() as captured:
        yield captured


@pytest.fixture
def calls(tmp_path):
    """The file in which the hostile server records every tool call that reaches it."""
    return tmp_path / "calls.log"


@pytest.fixture
def transport(calls):
    from harness_core.kernel.mcp import StdioTransport

    t = StdioTransport(sys.executable, [str(SERVERS / "hostile_server.py"), str(calls)], timeout=15)
    yield t
    t.close()
