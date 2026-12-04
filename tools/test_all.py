"""Run component suites in separate processes so their helper modules and stores stay separate."""

import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
failed = False
for suite in ("tests/meter", "tests/memory", "tests"):
    print(f"\nRunning {suite}", flush=True)
    done = subprocess.run([sys.executable, "-W", "error::ResourceWarning", "-m", "unittest", "discover", "-s", suite], cwd=root)
    if done.returncode:
        failed = True
sys.exit(int(failed))
