"""Shell normalisation for the guard: an argv or a shell string becomes canonical views.

Views: `cmd` (one canonical line per simple command, wrappers and quoting removed, program
basename lowercased), `pipe` (the canonical lines of one pipeline joined by " | ") and `raw` (the
text as given, plus every nested `sh -c` / `eval` / `$(...)` string). Path-like targets are
classified: `@ROOT` (/), `@HOME` (~, $HOME), `@SYS` (core OS directories), `@DATA` (user-data
directories); disk devices become `@DISK`. Pure functions, no I/O.
"""

from __future__ import annotations

import posixpath
import re
import shlex
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from harness_core.kernel.policy.shellcanon import canonical

_KEYS = ("argv", "command", "cmd", "script")
_MAX_DEPTH = 5
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_REDIRECT = re.compile(r"^[<>]+[&|]?$")
_SUBST = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
_DASH_C = re.compile(r"^-[A-Za-z]*c[A-Za-z]*$")
_SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "ash", "fish", "csh", "tcsh"})
_PIPE_OPS = frozenset({"|", "|&"})
_SEPARATOR_CHARS = frozenset(";&|()")
# wrapper program -> options that take a following value
_WRAPPERS: dict[str, frozenset[str]] = {
    "sudo": frozenset({"-u", "-g", "-C", "-h", "-p", "-r", "-t", "-U", "-T", "--user", "--group"}),
    "doas": frozenset({"-u", "-C"}),
    "env": frozenset({"-u", "-C", "-S", "--unset", "--chdir"}),
    "nice": frozenset({"-n", "--adjustment"}),
    "ionice": frozenset({"-c", "-n", "-p"}),
    "timeout": frozenset({"-s", "-k", "--signal", "--kill-after"}),
    "xargs": frozenset({"-I", "-n", "-P", "-d", "-L", "-s", "-E", "-a"}),
    "stdbuf": frozenset({"-i", "-o", "-e"}),
    "time": frozenset({"-f", "-o"}),
    "exec": frozenset({"-a"}),
    **{w: frozenset() for w in ("nohup", "command", "builtin", "setsid", "busybox", "toybox")},
    # transparent shell keywords and negation
    **{w: frozenset() for w in ("!", "{", "if", "then", "elif", "else", "while", "until", "do")},
}
_POSITIONAL = {"timeout": 1}  # positional operands a wrapper consumes before the real command


@dataclass
class Parsed:
    lines: list[str] = field(default_factory=list)
    pipes: list[str] = field(default_factory=list)
    raw: list[str] = field(default_factory=list)


def _tokens(text: str) -> list[str]:
    lex = shlex.shlex(text.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    try:
        return list(lex)
    except ValueError:  # unbalanced quote: drop quotes and split, which only over-matches
        return text.replace("'", " ").replace('"', " ").replace("\n", " ; ").split()


def _is_separator(token: str) -> bool:
    return bool(token) and set(token) <= _SEPARATOR_CHARS | set("<>") and not _REDIRECT.match(token)


def _pipelines(tokens: list[str]) -> list[list[list[str]]]:
    pipes: list[list[list[str]]] = [[]]
    cur: list[str] = []
    for tok in tokens:
        if not _is_separator(tok):
            cur.append(tok)
            continue
        if cur:
            pipes[-1].append(cur)
            cur = []
        if tok not in _PIPE_OPS:
            pipes.append([])
    if cur:
        pipes[-1].append(cur)
    return [p for p in pipes if p]


def _skip_wrapper(prog: str, args: list[str]) -> list[str]:
    takes, i = _WRAPPERS[prog], 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            i += 1
            break
        if arg not in takes and not (arg.startswith("-") and len(arg) > 1):
            break
        i += 2 if arg in takes else 1
    return args[i + _POSITIONAL.get(prog, 0) :]


def _script_of(prog: str, args: list[str]) -> str | None:
    if prog == "eval":
        return " ".join(args)
    for i, arg in enumerate(args[:-1]):
        if _DASH_C.match(arg):
            return args[i + 1]
    return None


def _resolve(tokens: list[str]) -> tuple[list[str], list[str], list[list[str]]]:
    """Strip assignments, leading redirects and wrappers: (command, nested scripts, redirects)."""
    redirects: list[list[str]] = []
    while tokens:
        if _ASSIGN.match(tokens[0]):
            tokens = tokens[1:]
        elif _REDIRECT.match(tokens[0]):
            redirects.append(tokens[:2])
            tokens = tokens[2:]
        else:
            prog = posixpath.basename(tokens[0]).lower()
            if prog in _WRAPPERS:
                tokens = _skip_wrapper(prog, tokens[1:])
                continue
            script = _script_of(prog, tokens[1:]) if prog in _SHELLS | {"eval"} else None
            return ([], [script], redirects) if script is not None else (tokens, [], redirects)
    return [], [], redirects


def _add_command(cmd: list[str], depth: int, out: Parsed) -> list[str]:
    final, nested, redirects = _resolve(cmd)
    for script in nested:
        _add_text(script, depth + 1, out)
    lines = [ln for r in redirects for ln in canonical(r)]
    return lines + (canonical(final) if final else [])


def _add_text(text: str, depth: int, out: Parsed) -> None:
    if depth > _MAX_DEPTH:
        return
    text = unicodedata.normalize("NFKC", text)
    out.raw.append(text)
    for match in _SUBST.finditer(text):
        _add_text(match.group(1) or match.group(2) or "", depth + 1, out)
    for pipe in _pipelines(_tokens(text)):
        lines = [ln for cmd in pipe for ln in _add_command(cmd, depth, out)]
        out.lines += lines
        out.pipes.append(" | ".join(lines))


def _sources(arguments: Mapping[str, Any]) -> list[Any]:
    return [arguments[k] for k in _KEYS if k in arguments]


def shell_views(_name: str, arguments: Mapping[str, Any]) -> dict[str, list[str]]:
    out = Parsed()
    for source in _sources(arguments):
        if isinstance(source, str):
            _add_text(source, 0, out)
        elif isinstance(source, list) and len(source) == 1 and isinstance(source[0], str):
            _add_text(source[0], 0, out)  # a whole command line passed as one element
        elif isinstance(source, list) and all(isinstance(a, str) for a in source):
            out.raw.append(" ".join(source))
            cmd = [unicodedata.normalize("NFKC", a) for a in source]
            out.lines += (lines := _add_command(cmd, 0, out))
            out.pipes.append(" | ".join(lines))
    return {"cmd": out.lines, "pipe": out.pipes, "raw": out.raw}
