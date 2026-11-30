"""Context management (S6): token estimate, deterministic compaction, protocol-shaped Context view."""

from harness_core.kernel.context.compactor import CompactionStats, Compactor, Summarizer
from harness_core.kernel.context.context import Context
from harness_core.kernel.context.instructions import InstructionError, Layer, merge_layers
from harness_core.kernel.context.tokens import estimate_tokens

__all__ = [
    "CompactionStats",
    "Compactor",
    "Context",
    "InstructionError",
    "Layer",
    "Summarizer",
    "estimate_tokens",
    "merge_layers",
]
