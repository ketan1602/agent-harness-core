"""One entry point: python -m harness_core.measure.cli <matrix|inventory|panel|gateway-arm|probes|gateway-ua>."""
from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

SUBCOMMANDS = {
    "matrix": "harness_core.measure.matrix_runner",
    "inventory": "harness_core.measure.inventory_runner",
    "panel": "harness_core.measure.panel_runner",
    "gateway-arm": "harness_core.measure.arm",
    "probes": "harness_core.measure.probes_runner",
    "gateway-ua": "harness_core.gateway.diagnostics",
}
LOADS_DOTENV = frozenset({"matrix", "gateway-arm", "gateway-ua"})  # probes read no .env


def emit(message: str, stream: str = "out") -> None:
    print(message, file=sys.stderr if stream == "err" else sys.stdout)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="harness_core.measure.cli")
    sub = ap.add_subparsers(dest="command", required=True)
    modules = {}
    for name, path in SUBCOMMANDS.items():
        module = modules[name] = importlib.import_module(path)
        module.add_arguments(sub.add_parser(name, description=module.DESCRIPTION,
                                            formatter_class=argparse.RawDescriptionHelpFormatter))
    args = ap.parse_args(argv)
    if args.command in LOADS_DOTENV:
        from dotenv import load_dotenv
        load_dotenv(Path.cwd() / ".env")
    return modules[args.command].run(args, emit)


if __name__ == "__main__":
    sys.exit(main())
