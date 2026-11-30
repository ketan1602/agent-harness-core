"""Kernel-owned constants a profile is checked against. Profiles may tighten these, never
loosen them."""

SUPPORTED_CONTRACT_VERSIONS = (1,)
CORE_HOOKS = ("trace", "scrubbing")  # protected chain prefix: cannot be removed or reordered
WRITE_TIERS = ("reversible_write", "irreversible_write")
# Hard-limit ceilings: a bound above these is effectively unbounded.
MAX_STEPS_CEILING = 200
MAX_COST_CEILING_USD = 50.0
MAX_WALL_CLOCK_CEILING_MIN = 240.0
TRACE_SWITCHES = (
    "enabled",
    "disable",
    "disabled",
    "filter",
    "drop",
    "exclude",
    "redact_all",
)  # trace_extras keys that would weaken the trace floor
MIN_SAMPLE_RATE = 0.05  # baseline random online-eval sample is 5 to 10 percent
