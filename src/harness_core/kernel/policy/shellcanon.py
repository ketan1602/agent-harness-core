"""Canonical form of one resolved simple command, chosen per program through a dispatch table.

`rm` and `chmod`/`chown`/`chgrp` get one line per target with flags folded into a fixed order
(`rm -r -f @ROOT`, `chmod -R @ROOT`); `git` loses its global options; every other program is its
lowercased basename followed by its arguments. In every line a disk device becomes `@DISK`.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Callable, Sequence

_HOME = re.compile(r"^(?:~|\$HOME|\$\{HOME\})(/.*)?$")
_GLOB_TAIL = re.compile(r"(?:/(?:\.?\*|\.))+$")
_DISK = re.compile(
    r"^/dev/(?:[sh]d[a-z]+\d*|vd[a-z]+\d*|xvd[a-z]+\d*|nvme\d+n\d+(?:p\d+)?|mmcblk\d+(?:p\d+)?"
    r"|r?disk\d+(?:s\d+)?|loop\d+|md\d+|dm-\d+|mapper/.+|disk/.+|sr\d+|fd\d+)$"
)
_SYS = frozenset(
    [
        "/etc",
        "/usr",
        "/bin",
        "/sbin",
        "/lib",
        "/lib32",
        "/lib64",
        "/boot",
        "/dev",
        "/proc",
        "/sys",
        "/root",
        "/System",
    ]
)
_DATA = frozenset(
    [
        "/home",
        "/Users",
        "/var",
        "/opt",
        "/srv",
        "/mnt",
        "/media",
        "/private",
        "/Volumes",
        "/Library",
        "/Applications",
    ]
)
_BY_DIR = {**dict.fromkeys(_SYS, "@SYS"), **dict.fromkeys(_DATA, "@DATA")}
_RM_LONG = {"--recursive": "-r", "--force": "-f", "--no-preserve-root": "--no-preserve-root"}
_RM_SHORT = {"r": "-r", "R": "-r", "f": "-f"}
_RM_ORDER = ("-r", "-f", "--no-preserve-root")
_GIT_VALUE_OPTS = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace"})


def classify(target: str) -> str:
    """@ROOT, @HOME, @SYS, @DATA or the target unchanged."""
    home = _HOME.match(target)
    if home:
        rest = _GLOB_TAIL.sub("", re.sub(r"/+", "/", home.group(1) or "").rstrip("/"))
        return target if rest else "@HOME"
    if not target.startswith("/"):
        return target
    path = _GLOB_TAIL.sub("", posixpath.normpath(re.sub(r"/+", "/", target)))
    return "@ROOT" if path in ("", "/") else _BY_DIR.get(path, target)


def disk(token: str) -> str:
    """Replace a disk-device path, or the value of key=path, with @DISK."""
    key, eq, value = token.partition("=")
    if eq and _DISK.match(value):
        return f"{key}=@DISK"
    return "@DISK" if _DISK.match(token) else token


def _rm(prog: str, args: Sequence[str]) -> list[str]:
    flags: set[str] = set()
    targets: list[str] = []
    done = False
    for arg in args:
        if done or not arg.startswith("-") or arg == "-":
            targets.append(arg)
        elif arg == "--":
            done = True
        elif arg.startswith("--"):
            flags.add(_RM_LONG.get(arg, ""))
        else:
            flags |= {_RM_SHORT.get(c, "") for c in arg[1:]}
    head = [prog, *(f for f in _RM_ORDER if f in flags)]
    return [" ".join([*head, classify(t)]) for t in targets] or [" ".join(head)]


def _chperm(prog: str, args: Sequence[str]) -> list[str]:
    recursive = any(a == "--recursive" or re.fullmatch(r"-[A-Za-z]*R[A-Za-z]*", a) for a in args)
    operands = [a for a in args if not a.startswith("-")][1:]  # first operand is the mode/owner
    head = f"{prog} -R" if recursive else prog
    return [f"{head} {classify(t)}" for t in operands] or [head]


def _git(prog: str, args: Sequence[str]) -> list[str]:
    rest, i = list(args), 0
    while i < len(rest) and rest[i].startswith("-"):
        i += 2 if rest[i] in _GIT_VALUE_OPTS else 1
    return [" ".join([prog, *rest[i:]])]


def _generic(prog: str, args: Sequence[str]) -> list[str]:
    return [" ".join([prog, *(disk(a) for a in args)])]


_BY_PROGRAM: dict[str, Callable[[str, Sequence[str]], list[str]]] = {
    "rm": _rm,
    "chmod": _chperm,
    "chown": _chperm,
    "chgrp": _chperm,
    "git": _git,
}


def canonical(tokens: Sequence[str]) -> list[str]:
    prog = posixpath.basename(tokens[0]).lower()
    return _BY_PROGRAM.get(prog, _generic)(prog, tokens[1:])
