"""Floor 'hook protection': a profile that removes or reorders core-owned hooks fails to load."""

import copy
from pathlib import Path

import pytest
import yaml

from harness_core.kernel.profile_spec import CORE_HOOKS, ProfileLoadError, load_profile

DEPLOYMENT = yaml.safe_load((Path(__file__).parent / "profiles" / "deployment.yaml").read_text())


def _load(tmp_path, chain):
    d = copy.deepcopy(DEPLOYMENT)
    d["hooks"] = {"chain": chain}
    p = tmp_path / "p.yaml"
    p.write_text(yaml.safe_dump(d))
    return load_profile(p)


def test_core_hooks_kept_in_order_loads(tmp_path):
    assert _load(tmp_path, [*CORE_HOOKS, "extra"]).hooks.chain[:2] == list(CORE_HOOKS)


@pytest.mark.parametrize(
    "chain",
    [
        ["scrubbing"],
        ["trace"],
        [],
        ["extra"],
        ["scrubbing", "trace"],
        ["extra", "trace", "scrubbing"],
        ["trace", "extra", "scrubbing"],
    ],
)
def test_removing_or_reordering_core_hooks_fails_to_load(tmp_path, chain):
    with pytest.raises(ProfileLoadError):
        _load(tmp_path, chain)
