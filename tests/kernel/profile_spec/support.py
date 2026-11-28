"""Shared helpers: mutate the example deployment profile, write it, parse and lint it."""

import copy
from pathlib import Path

import yaml

from harness_core.kernel.profile_spec import lint, parse_profile

PROFILES = Path(__file__).resolve().parent.parent / "profiles"
BASE = yaml.safe_load((PROFILES / "deployment.yaml").read_text())


def build(tmp_path, mutate=None, drop=()):
    d = copy.deepcopy(BASE)
    for k in drop:
        d.pop(k)
    if mutate:
        mutate(d)
    p = tmp_path / "p.yaml"
    p.write_text(yaml.safe_dump(d))
    return p


def rules_hit(tmp_path, mutate=None, drop=()):
    return {v.rule for v in lint(parse_profile(build(tmp_path, mutate, drop)))}
