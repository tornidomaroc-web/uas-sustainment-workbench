"""Run `uasw` with this machine's clock read as one fixed instant (issue #176).

    python tests/clocked.py 2025-09-01T03:00:00Z --db fleet.sqlite record ...

The first argument is the instant; the rest are uasw's own. This process fixes the one read
of the system clock, `uas_workbench.clock._instant`, then runs `uas_workbench.service.cli`
as `python -m uas_workbench.service.cli` runs it. The machine's UTC offset is left to the
operating system: a test sets it with the TZ environment variable, which the C runtime reads
when the process starts, on Windows and on Linux alike, so the clock's conversion to local
time is the real one. A version with no clock seam is refused, with nothing run.
"""

from __future__ import annotations

import runpy
import sys
from datetime import UTC, datetime


def main() -> None:
    at = datetime.fromisoformat(sys.argv[1]).astimezone(UTC)
    try:
        from uas_workbench import clock
    except ImportError:
        sys.exit("refused: this uas_workbench has no clock seam (uas_workbench.clock) to fix")
    clock._instant = lambda: at
    sys.argv = ["uasw", *sys.argv[2:]]
    runpy.run_module("uas_workbench.service.cli", run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
