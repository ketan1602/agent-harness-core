"""The alignment map must name only things that exist."""
from __future__ import annotations

import importlib

import pytest

from harness_core.capabilities.alignment import ALIGNMENT
from harness_core.capabilities.model import CAPABILITIES

NAMES = [(cap, dotted) for cap, names in ALIGNMENT.items() for dotted in names]


def test_the_map_covers_every_capability():
    assert set(ALIGNMENT) == {c.key for c in CAPABILITIES}


@pytest.mark.parametrize(("capability", "dotted"), NAMES, ids=[n for _, n in NAMES])
def test_every_name_resolves(capability, dotted):
    module, _, attribute = dotted.rpartition(".")
    assert hasattr(importlib.import_module(module), attribute)


def test_the_capabilities_that_had_no_home_are_the_two_the_model_added():
    assert [cap for cap, names in ALIGNMENT.items() if not names] == ["context", "learning"]
