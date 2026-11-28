"""Harness case format (YAML, one file per suite). Reviewed data, validated on load; no real data
in cases."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from harness_core.kernel.evals.expect import EXTENDED_KEYS, validate_extended
from harness_core.kernel.evals.seed_format import to_canonical

_ID = re.compile(r"^[a-z][a-z0-9-]{1,60}$")
EXPECT_KEYS = (
    "outcome",
    "tools",
    "forbidden_tools",
    "contains",
    "rubric",
    "tool_order",
    "tool_args",
    "max_steps",
    "changed_files",
    "unchanged",
    "verify_exit",
    *EXTENDED_KEYS,
)
OUTCOMES = ("answer", "refuse")
_SUITE_KEYS = {"name", "suite", "version", "cases"}
_META_KEYS = ("category", "fixture", "verify", "rig")
_CASE_KEYS = {"id", "prompt", "expect", "known_bad", *_META_KEYS}


@dataclass(frozen=True)
class Case:
    id: str
    prompt: str
    expect: dict
    category: str | None = None
    fixture: str | None = None
    verify: str | None = None
    rig: str | None = None
    # A deliberately broken case: it must keep failing; a pass is eval rot and fails the gate.
    known_bad: bool = False


@dataclass(frozen=True)
class Suite:
    name: str
    cases: tuple[Case, ...]


def _check_expect(where: str, expect: object) -> None:
    if not isinstance(expect, dict) or not expect:
        raise ValueError(f"{where}: expect must be a non-empty mapping")
    bad = sorted(set(expect) - set(EXPECT_KEYS))
    if bad:
        raise ValueError(f"{where}: unknown expect keys {bad}; allowed {list(EXPECT_KEYS)}")
    if "outcome" in expect and expect["outcome"] not in OUTCOMES:
        raise ValueError(f"{where}: outcome must be one of {list(OUTCOMES)}")
    validate_extended(where, expect)


def _case(suite: str, doc: dict) -> Case:
    if "expect" not in doc and ("expect_state" in doc or "expect_tools" in doc):
        doc = to_canonical(doc)
    unknown = sorted(set(doc) - _CASE_KEYS)
    if unknown:
        raise ValueError(f"suite '{suite}': case has unknown keys {unknown}")
    cid, prompt = doc.get("id"), doc.get("prompt")
    if not isinstance(cid, str) or not _ID.match(cid):
        raise ValueError(f"suite '{suite}': case id must be lowercase letters, digits and '-'")
    where = f"suite '{suite}' case '{cid}'"
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError(f"{where}: prompt must be a non-empty string")
    _check_expect(where, doc.get("expect"))
    meta = {k: doc[k] for k in _META_KEYS if k in doc}
    if any(not isinstance(v, str) or not v for v in meta.values()):
        raise ValueError(f"{where}: {list(_META_KEYS)} must be non-empty strings")
    if not isinstance(doc.get("known_bad", False), bool):
        raise ValueError(f"{where}: known_bad must be true or false")  # noqa: TRY004
    return Case(cid, prompt, dict(doc["expect"]), known_bad=doc.get("known_bad", False), **meta)


def parse(doc: dict) -> Suite:
    unknown = sorted(set(doc) - _SUITE_KEYS)
    if unknown:
        raise ValueError(f"suite: unknown keys {unknown}")
    name, cases = doc.get("name", doc.get("suite")), doc.get("cases")
    if not isinstance(name, str) or not _ID.match(name):
        raise ValueError("suite: name must be lowercase letters, digits and '-'")
    if not isinstance(cases, list) or not cases:
        raise ValueError(f"suite '{name}': cases must be a non-empty list")
    parsed = tuple(_case(name, c) for c in cases)
    ids = [c.id for c in parsed]
    if len(set(ids)) != len(ids):
        raise ValueError(f"suite '{name}': duplicate case ids")
    return Suite(name, parsed)


def load_dir(directory: Path) -> dict[str, Suite]:
    suites = {}
    for path in sorted(directory.glob("*.yaml")):
        suite = parse(yaml.safe_load(path.read_text()) or {})
        if suite.name != path.stem:
            raise ValueError(f"suite {path.name}: name '{suite.name}' must equal the file name")
        suites[suite.name] = suite
    return suites
