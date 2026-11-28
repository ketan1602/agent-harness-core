"""Eval-gate thresholds, the one place they are defined.

PLACEHOLDERS: seed tasks are synthetic, so thresholds from real tasks replace these values."""

MAX_PASS_DROP = 0.05  # absolute drop in pass rate
MIN_PASS_RATE = 0.0  # absolute floor, whatever the baseline says
MAX_COST_GROWTH = 0.10  # relative growth of mean cost per case
MAX_STEPS_GROWTH = 0.10  # relative growth of mean steps per case
DEFAULT_BASELINE = "evals/baselines/baseline.json"
