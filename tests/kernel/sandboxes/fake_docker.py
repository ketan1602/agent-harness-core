"""A fake `docker` executable for unit tests. It records every invocation (argv and the full
environment it was given) and answers from a behaviour file. It never runs a container."""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

_SCRIPT = r"""#!__PY__
import json, os, sys, time, pathlib
STATE = pathlib.Path(__STATE__)
args = sys.argv[1:]
bf = STATE / "behavior.json"
beh = json.loads(bf.read_text()) if bf.exists() else {}
stdin = b""
if args[:1] == ["exec"] and "-i" in args[:4]:
    stdin = sys.stdin.buffer.read()
rec = {"argv": args, "env": dict(os.environ), "stdin_len": len(stdin)}
with open(STATE / "calls.jsonl", "a") as f:
    f.write(json.dumps(rec) + "\n")
def fail(msg, code=1):
    sys.stderr.write(msg + "\n")
    sys.exit(code)
cmd = args[0]
if cmd in ("run", "version") and beh.get("daemon_down"):
    fail("Cannot connect to the Docker daemon at unix:///x. Is the docker daemon running?")
if cmd == "run":
    if beh.get("run_stderr"):
        fail(beh["run_stderr"], beh.get("run_exit", 125))
    print("fakeid")
elif cmd == "version":
    print("27.0.0")
elif cmd == "ps":
    print("\n".join(beh.get("leaked", [])))
elif cmd == "rm":
    if beh.get("rm_fail"):
        fail("Error response from daemon: boom")
    done = STATE / "removed.txt"
    seen = done.read_text().split() if done.exists() else []
    name = args[-1]
    if name in seen:
        fail("Error response from daemon: No such container: " + name)
    done.write_text(" ".join([*seen, name]))
elif cmd == "exec":
    i = 1
    while args[i].startswith("-"):
        i += 2 if args[i] == "-w" else 1
    argv = args[i + 1:]
    if beh.get("daemon_gone"):
        fail("Error response from daemon: No such container: " + args[i])
    if argv[0] == "tar":
        n = len(list((STATE / "uploads").glob("*.tar"))) if (STATE / "uploads").exists() else 0
        (STATE / "uploads").mkdir(exist_ok=True)
        (STATE / "uploads" / (str(n) + ".tar")).write_bytes(stdin)
        if beh.get("tar_fail"):
            fail("tar: disk full", 2)
    elif argv[0] == "cat":
        files = beh.get("files", {})
        if argv[-1] not in files:
            fail("cat: " + argv[-1] + ": No such file or directory")
        sys.stdout.write(files[argv[-1]])
    else:
        time.sleep(beh.get("exec_sleep", 0))
        sys.stdout.write(beh.get("exec_text", "") + "x" * beh.get("exec_out_bytes", 0))
        sys.stdout.flush()
        sys.exit(beh.get("exec_exit", 0))
"""


class FakeDocker:
    def __init__(self, directory: Path) -> None:
        self.state = directory / "fake-docker-state"
        self.state.mkdir()
        self.path = directory / "docker"
        text = _SCRIPT.replace("__PY__", sys.executable).replace("__STATE__", repr(str(self.state)))
        self.path.write_text(text)
        self.path.chmod(self.path.stat().st_mode | stat.S_IEXEC)

    def set(self, **behavior) -> None:
        (self.state / "behavior.json").write_text(json.dumps(behavior))

    def calls(self) -> list[dict]:
        log = self.state / "calls.jsonl"
        return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []

    def of(self, verb: str) -> list[dict]:
        return [c for c in self.calls() if c["argv"][0] == verb]

    def execs(self) -> list[list[str]]:
        """argv of `docker exec` calls that ran a user command (not tar or cat plumbing)."""
        out = []
        for c in self.of("exec"):
            argv = c["argv"]
            i = 1
            while argv[i].startswith("-"):
                i += 2 if argv[i] == "-w" else 1
            if argv[i + 1] not in ("tar", "cat"):
                out.append(argv[i + 1 :])
        return out

    def uploads(self) -> list[bytes]:
        d = self.state / "uploads"
        return [p.read_bytes() for p in sorted(d.glob("*.tar"))] if d.exists() else []
