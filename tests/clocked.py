"""Run `uasw` with this machine's clock read as one fixed instant (issue #176).

    python tests/clocked.py 2025-09-01T03:00:00Z --db fleet.sqlite record ...
    python tests/clocked.py @clock.txt --db fleet.sqlite serve ...

The first argument is the instant; the rest are uasw's own. This process fixes the one read
of the system clock, `uas_workbench.clock._instant`, then runs `uas_workbench.service.cli`
as `python -m uas_workbench.service.cli` runs it. The machine's UTC offset is left to the
operating system: a test sets it with the TZ environment variable, which the C runtime reads
when the process starts, on Windows and on Linux alike, so the clock's conversion to local
time is the real one. A version with no clock seam is refused, with nothing run.

With `@` and a file's path, the instant is read from that file every time the clock is read,
so a test moves the clock of a service that is running by writing the file (issue #179).
"""

from __future__ import annotations

import runpy
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path


def reader(given: str) -> Callable[[], datetime]:
    """The clock read `given` asks for: one instant, or the instant a file holds now."""
    if given.startswith("@"):
        source = Path(given[1:])
        return lambda: datetime.fromisoformat(source.read_text("ascii").strip()).astimezone(UTC)
    at = datetime.fromisoformat(given).astimezone(UTC)
    return lambda: at


def main() -> None:
    read = reader(sys.argv[1])
    read()  # an instant that cannot be read is refused here, before anything runs
    try:
        from uas_workbench import clock
    except ImportError:
        sys.exit("refused: this uas_workbench has no clock seam (uas_workbench.clock) to fix")
    clock._instant = read
    sys.argv = ["uasw", *sys.argv[2:]]
    runpy.run_module("uas_workbench.service.cli", run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
