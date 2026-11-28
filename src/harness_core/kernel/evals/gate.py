"""Eval-gate baseline step: compare a results file against a stored baseline.

Usage: python -m harness_core.kernel.evals.gate --results RESULTS.json [--baseline BASELINE.json]
[--write-baseline] [--max-pass-drop F] [--min-pass-rate F] [--max-cost-growth F]
[--max-steps-growth F]

RESULTS.json is a list of CaseResult dicts. A missing baseline never skips or fails the gate: the
first run is recorded as a PROVISIONAL baseline (loud output, exit 0) and the next runs compare
against it. An existing baseline is never overwritten here, except by an explicit
--write-baseline. Thresholds live in harness_core.kernel.evals.gate_config."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from harness_core.kernel.evals.baseline import (
    Thresholds,
    compare,
    eval_rot,
    load,
    results_from_dicts,
    save,
    snapshot,
)
from harness_core.kernel.evals.gate_config import DEFAULT_BASELINE


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results")
    ap.add_argument("--baseline", default=DEFAULT_BASELINE)
    ap.add_argument("--write-baseline", action="store_true")
    for field, default in vars(Thresholds()).items():
        ap.add_argument(f"--{field.replace('_', '-')}", type=float, default=default)
    return ap


def _out(text: str, stream=sys.stdout) -> None:
    stream.write(text + "\n")


def _verdict(problems: list[str]) -> int:
    for p in problems:
        _out(f"eval-gate: REGRESSION {p}", sys.stderr)
    _out(f"eval-gate: {'FAIL' if problems else 'ok'} ({len(problems)} regression(s))")
    return 1 if problems else 0


def _first_run(path: str, current: dict, explicit: bool) -> int:
    save(path, {**current, "provisional": not explicit})
    kind = "baseline" if explicit else "PROVISIONAL baseline"
    _out(
        f"eval-gate: NO BASELINE EXISTED, recorded this run as the {kind} at {path} "
        f"(date {current['date']}, case set {current['case_set_hash'][:12]}). "
        "Compare starts from the next run."
    )
    return _verdict(eval_rot(current))


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not args.results:
        _out("eval-gate: no --results given, nothing to compare (pass --results RESULTS.json)")
        return 0
    rows = json.loads(Path(args.results).read_text(encoding="utf-8"))
    current = snapshot(results_from_dicts(rows))
    if args.write_baseline or not Path(args.baseline).exists():
        return _first_run(args.baseline, current, args.write_baseline)
    base = load(args.baseline)
    if base.get("provisional"):
        _out(
            f"eval-gate: comparing against a PROVISIONAL baseline (recorded {base['date']}, "
            f"case set {base['case_set_hash'][:12]}); review and replace it with real tasks"
        )
    limits = Thresholds(**{k: getattr(args, k) for k in vars(Thresholds())})
    return _verdict(compare(base, current, limits))


if __name__ == "__main__":
    raise SystemExit(main())
