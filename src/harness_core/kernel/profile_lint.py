"""CLI: python -m harness_core.kernel.profile_lint <file>...

Exit 0 all clean, 1 lint violations, 2 a profile failed to load or usage error."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from harness_core.kernel.profile_spec import ProfileLoadError, lint, parse_profile


def main(argv: Sequence[str] | None = None) -> int:
    paths = list(sys.argv[1:] if argv is None else argv)
    if not paths:
        sys.stderr.write("usage: python -m harness_core.kernel.profile_lint <file>...\n")
        return 2
    worst = 0
    for path in paths:
        try:
            violations = lint(parse_profile(path))
        except ProfileLoadError as exc:
            sys.stderr.write(f"LOAD-ERROR {exc}\n")
            worst = 2
            continue
        for v in violations:
            sys.stderr.write(f"{path}: {v.rule}: {v.message}\n")
        sys.stdout.write(f"{path}: {'FAIL' if violations else 'OK'}\n")
        worst = max(worst, 1 if violations else 0)
    return worst


if __name__ == "__main__":
    sys.exit(main())
