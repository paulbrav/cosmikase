"""Run from a checkout without consulting PYTHONPATH or the working directory."""

import sys
from pathlib import Path

if sys.version_info < (3, 12):  # noqa: UP036
    sys.exit("Cosmikase needs system Python 3.12+ (Pop!_OS 26.04 ships 3.14).")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cosmikase.cli import main  # noqa: E402

raise SystemExit(main())
