"""The engine never depends on the agent loop: importing it must not load the kernel."""

import subprocess
import sys

CODE = (
    "import sys, harness_core.engine, harness_core.engine.worker, "
    "harness_core.engine.triggers, harness_core.engine.testkit;"
    "bad = [m for m in sys.modules if m.startswith('harness_core.kernel')];"
    "sys.exit(1 if bad else 0)"
)


def test_importing_the_engine_does_not_import_the_kernel():
    done = subprocess.run(
        [sys.executable, "-c", CODE], check=False, capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0, done.stderr
