"""The one place the workbench reads the clock (issue #176).

A time the operator leaves out is the machine's present: an entry recorded with no `--at`, a
reading with no `--as-of`, a service read with no `as_of`. It is taken here, written with this
machine's UTC offset at that instant, so that its date as given is the machine's local date
and a calendar interval counts at the bound of #174 (life.model.counted_from, counted_to): from
the earlier of a start's two dates, to the later of an end's. A machine whose zone is UTC
reads as before. Stamps that only say when something was made or recorded are this same
instant, shown in UTC.

A read the service answers with no `as_of` has no machine of its reader's to ask: the server
does not know the reader's zone (issue #179). It is taken here too, `latest()`: the same
instant written at UTC+14:00, the latest local time in use anywhere, so that its date as given
is a date no reader's own date is later than, and the same bound takes it.

`_instant` is the only read of the system clock; tests fix it. Every caller reads the clock
through this module (`clock.now()`), never a name imported from it, so fixing `_instant`
fixes every surface (tests/test_local_offset_default.py).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, tzinfo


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


class Latest(tzinfo):
    """UTC+14:00, the latest local time in use anywhere, as the zone of a time nobody sent.

    A class of its own, so that a computation can tell a time written here from one a reader
    sent at +14:00, and say which date it counted to and why (life.engine.counted_to_clause)."""

    OFFSET = timedelta(hours=14)

    def utcoffset(self, dt: datetime | None) -> timedelta:
        return self.OFFSET

    def dst(self, dt: datetime | None) -> timedelta:
        return timedelta(0)

    def tzname(self, dt: datetime | None) -> str:
        return "UTC+14:00"


LATEST = Latest()


def latest() -> datetime:
    """The present instant written at UTC+14:00 (issue #179): what a service read with no
    `as_of`, and the gauges, are computed at. No local date anywhere is later than its date as
    given, so a calendar item counted to it reads late for no reader; it reads up to one day
    early for a reader west of +14:00, and up to two west of -10:00. The instant is unchanged,
    whatever zone this machine is in."""
    return local(now(), LATEST)
