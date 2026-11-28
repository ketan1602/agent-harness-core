"""The one fixed program the in-sandbox workspace runs inside the container (cwd = workspace root).

Nothing is ever interpolated into it: the mode, the path and the skip list arrive as separate argv
items (`python -c SCRIPT mode rel skip_json`), so a hostile file name is only ever data. Output is
a single JSON document, so names containing newlines or tabs cannot corrupt it. Confinement is
checked by realpath inside the container; the host adds the lexical `check_rel` rules."""

from __future__ import annotations

import json
import shlex
from typing import Any

from harness_core.kernel.tools.errors import ToolError

SCRIPT = r"""
import hashlib, json, os, sys
mode, rel, skip = sys.argv[1], sys.argv[2], set(json.loads(sys.argv[3]))
root = os.path.realpath(".")
real = os.path.realpath(os.path.join(root, rel))
def inside(p):
    return p == root or p.startswith(root + os.sep)
def text_name(n):
    try:
        n.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False
def walk():
    if os.path.isfile(real):
        yield os.path.relpath(real, root), real
        return
    for d, dirs, names in os.walk(real):
        dirs[:] = sorted(x for x in dirs if x not in skip)
        for n in sorted(names):
            f = os.path.join(d, n)
            r = os.path.relpath(f, root)
            if os.path.isfile(f) and inside(os.path.realpath(f)) and text_name(r):
                yield r, f
def op_stat():
    if os.path.isfile(real):
        return {"kind": "file", "size": os.path.getsize(real)}
    return {"kind": "dir" if os.path.isdir(real) else "other"}
def op_list():
    if not os.path.isdir(real):
        return {"kind": "other"}
    names = [n for n in sorted(os.listdir(real)) if text_name(n)]
    return {"kind": "dir", "entries": [n + ("/" if os.path.isdir(os.path.join(real, n)) else "")
                                       for n in names]}
def op_files():
    return {"files": [[r, os.path.getsize(f)] for r, f in walk()]}
def op_snapshot():
    return {"files": [[r, hashlib.sha256(open(f, "rb").read()).hexdigest()] for r, f in walk()]}
def op_prepare():
    os.makedirs(os.path.dirname(real), exist_ok=True)
    return {"kind": "dir" if os.path.isdir(real) else "file"}
OPS = {"stat": op_stat, "list": op_list, "files": op_files, "snapshot": op_snapshot,
       "prepare": op_prepare}
if not inside(real):
    out = {"status": "escape"}
elif mode != "prepare" and not os.path.exists(real):
    out = {"status": "none"}
else:
    out = dict(OPS[mode](), status="ok")
print(json.dumps(out))
"""

MODES = ("stat", "list", "files", "snapshot", "prepare")


def command(python: str, mode: str, rel: str, skip: frozenset[str] = frozenset()) -> str:
    """The shell-quoted argv for the sandbox's run_command (which splits it back, never a shell)."""
    if mode not in MODES:
        raise ValueError(f"unknown workspace probe mode: {mode}")
    return shlex.join([python, "-c", SCRIPT, mode, rel, json.dumps(sorted(skip))])


def parse(stdout: str) -> dict[str, Any]:
    """The probe's JSON result. An escape is an error here so no caller can forget it."""
    try:
        doc = json.loads(stdout)
    except ValueError as exc:
        raise ToolError("workspace probe output was cut off or invalid") from exc
    if doc.get("status") == "escape":
        raise ToolError("path escapes the workspace")
    if doc.get("status") not in ("ok", "none"):
        raise ToolError("workspace probe failed")
    return doc
