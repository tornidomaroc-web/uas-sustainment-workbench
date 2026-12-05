"""The one place the workbench reads the clock (issue #176).

A time the operator leaves out is the machine's present: an entry recorded with no `--at`, a
reading with no `--as-of`, a service read with no `as_of`. It is taken here, written with this
machine's UTC offset at that instant, so that its date as given is the machine's local date
and a calendar interval counts at the bound of #174 (life.model.counted_from, counted_to): from
the earlier of a start's two dates, to the later of an end's. A machine whose zone is UTC
reads as before. Stamps that only say when something was made or recorded are this same
instant, shown in UTC.

`_instant` is the only read of the system clock; tests fix it. Every caller reads the clock
through this module (`clock.now()`), never a name imported from it, so fixing `_instant`
fixes every surface (tests/test_local_offset_default.py).
"""

from __future__ import annotations

from datetime import UTC, datetime, tzinfo


def _instant() -> datetime:
    """The present instant, in UTC."""
    return datetime.now(UTC)


def local(instant: datetime, zone: tzinfo | None = None) -> datetime:
    """`instant` written with the UTC offset `zone` has at that instant; with no zone, this
    machine's own, as the operating system gives it. The instant is unchanged. A UTC instant
    is converted to local time, never the reverse, so in an hour a daylight saving change
    repeats each of its two instants carries the offset in force at it, and an hour the change
    skips is never written."""
    return instant.astimezone(zone)


def now() -> datetime:
    """The present instant with this machine's UTC offset."""
    return local(_instant())
