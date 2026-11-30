"""Entry-point plugin registry for channel, provider, sandbox, skill_source and trigger_source."""

from harness_core.kernel.plugins.kinds import PREFIX, REQUIRED
from harness_core.kernel.plugins.registry import (
    PluginError,
    PluginRegistry,
    default_registry,
    names,
    register,
    resolve,
)

KINDS = tuple(REQUIRED)
__all__ = [
    "KINDS",
    "PREFIX",
    "PluginError",
    "PluginRegistry",
    "default_registry",
    "names",
    "register",
    "resolve",
]
