import os
import re
from pathlib import Path

import yaml

from harness_core.schemas import HarnessConfig

_ENV_RE = re.compile(r"\$\{([^}:]+)(?::-(.*?))?\}")


def _expand(value: str) -> str:
    def _replace(m: re.Match) -> str:
        name, default = m.group(1), m.group(2)
        return os.environ.get(name, default or "")
    return _ENV_RE.sub(_replace, value)


def _walk(obj: object) -> object:
    if isinstance(obj, dict):
        return {k: _walk(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_walk(v) for v in obj]
    if isinstance(obj, str):
        return _expand(obj)
    return obj


def load_config(config_path: str = "config/harness.yaml") -> HarnessConfig:
    """Load harness configuration from YAML. Falls back to defaults if file not found."""
    path = Path(config_path)
    if not path.exists():
        return HarnessConfig()
    with open(path) as f:
        raw = yaml.safe_load(f)
    harness_section = _walk(raw.get("harness", {}))
    return HarnessConfig(**harness_section)
