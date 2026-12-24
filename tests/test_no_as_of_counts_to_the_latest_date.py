"""A service read that sends no `as_of` counts to the latest local date anywhere (issue #179).

Since #176 a time left out is the present of the machine that reads it, with that machine's
UTC offset. That settles a command run on the operator's own machine. It cannot settle a
service read: the server does not know its reader's zone. With the service in UTC at 21:00 on
2026-08-31, a reader at +05:00, where it is 02:00 on 1 September, read an annual inspection
due by 2026-08-31 as "in 0 days", the aircraft serviceable, where the reader's own date gives
1 day overdue, unserviceable. The `/metrics` gauges read the same way, and were computed
again only after a write, so a calendar item that fell due while the service ran stayed as it
was at the last write.

Now a read with no `as_of`, and the gauges, count to the date at UTC+14:00, the latest local
date in use anywhere: no reader's own date is later, whatever zone the server is in. The cost
is a reading up to one day early, two for a reader west of -10:00. Each such answer names the
date in its `UASW-Counted-To` header, each calendar item's sentence says so where that date
is later than the UTC date, and `/metrics` carries the date as a series and is computed again
on a scrape once the date has changed. A read that sends `as_of` answers as before, and so
does every `uasw` command, which counts to its own machine's date (#176).

The cases run real processes: each `uasw` command its own, and `uasw serve` through
`tests/clocked.py`, its clock read from a file the test moves, its machine's zone set by the TZ
environment variable. Only zones at one fixed offset are used (UTC0; AAA5 is -05:00; AAA-5 is
+05:00; AAA-14 is +14:00), which glibc and the Windows C runtime read alike; none has
daylight saving, whose switch dates the two disagree on (issue #181).
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta, timezone
from email.message import Message
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from uas_workbench import clock
from uas_workbench.life.model import counted_to
from uas_workbench.service.app import create_app
from uas_workbench.service.store import Store

HERE = Path(__file__).parent
CLOCKED = HERE / "clocked.py"
FIXTURES = HERE / "fixtures"
LOG = FIXTURES / "alfa" / "2018-07-30_16-30-14.bin"
WHO = ["--by", "A. Tester, maintenance", "--statement", "work done as described"]
UASW = [sys.executable, "-m", "uas_workbench.service.cli", "--db", "fleet.sqlite"]
ZONES = ["UTC0", "AAA5", "AAA-5", "AAA-14"]

HEADER = "UASW-Counted-To"
ANNUAL, PACK = "the annual inspection", "battery pack BAT-1"
ANNUAL_DUE = "the annual inspection of aircraft X-1 is due by 2026-08-31, in 0 days"
ANNUAL_OVERDUE = "the annual inspection of aircraft X-1 was due by 2026-08-31 and is 1 day overdue"
PACK_LAST = (
    "battery pack BAT-1 on aircraft X-1 has 0 days left of its 24-calendar-month life limit, "
    "due by 2026-08-31"
)
PACK_PAST = (
    "battery pack BAT-1 on aircraft X-1 passed its 24-calendar-month life limit on 2026-08-31"
)
AS_OF_DESCRIPTION = (
    "Compute at this time instead of now. A time with an offset keeps it and one with none is "
    "UTC; a calendar item counts to the later of its date as given and its UTC date. Left out, "
    "now, counted to the date at UTC+14:00, the latest local date anywhere, so that no "
    "reader's own date is later (issue #179): a reading can be up to two days early, and the "
    "answer's UASW-Counted-To header names the date. Send your own offset to count to the "
    "later of your date as given and its UTC date."
)
# The routes that count no calendar item to a time nobody sent keep the description 0.6.8
# gave: a read of one with no `as_of` is not counted to UTC+14:00 and carries no header.
AS_OF_CUT_DESCRIPTION = (
    "Compute at this time instead of now. A time with an offset keeps it and one with none is "
    "UTC; a calendar item counts to the later of its date as given and its UTC date. Left out, "
    "now with this server machine's UTC offset (issue #176): a client in another zone sends "
    "its own offset."
)
COUNTED_HELP = (
    "# HELP uasw_calendar_counted_to The date the calendar items behind "
    "uasw_aircraft_by_status and uasw_due_items are counted to: the date at UTC+14:00, the "
    "latest local date anywhere, when they were last computed, so that no reader's own date "
    "is later. They are computed again on a scrape once that date has changed."
)


def counted(day: str, stamp: str) -> str:
    """The header of an answer counted to a date its reader did not send."""
    return (
        f"calendar items are counted to {day}, the date at UTC+14:00 (the latest local date "
        f"anywhere) at {stamp}, because no as_of was sent; no reader's own date is later, and "
        "a reading can be up to two days early. Send as_of with your UTC offset to count to "
        "the later of your date as given and its UTC date."
    )


def latest(day: str, utc: str) -> str:
    """What a calendar item counted to the latest date anywhere says, where that date is
    later than the UTC date."""
    return (
        f", counted to {day}, the latest local date anywhere (UTC+14:00) as no as_of was "
        f"sent, the later of that and its UTC date, {utc}"
    )


def given(day: str, utc: str) -> str:
    """What a calendar item counted to an `as_of` that was sent says (issue #174)."""
    return (
        f", counted to the computation date as given, {day}, the later of that and its UTC "
        f"date, {utc}"
    )


def env(tz: str | None) -> dict[str, str]:
    drop = ("UASW_WRITE_TOKEN", "UASW_FIXTURES", "UASW_DB", "TZ")
    out = {k: v for k, v in os.environ.items() if k not in drop}
    if tz is not None:
        out["TZ"] = tz
    return out


def ok(cwd: Path, *args: str) -> str:
    """One `uasw` command in a process of its own."""
    r = subprocess.run(
        [*UASW, *args], cwd=cwd, env=env("UTC0"), capture_output=True, text=True, timeout=180
    )
    assert r.returncode == 0, r.stderr
    return r.stdout


def at_clock(cwd: Path, instant: str, tz: str, *args: str) -> str:
    """One `uasw` command in a process of its own, its clock reading `instant` on a machine
    whose zone is `tz`."""
    r = subprocess.run(
        [sys.executable, str(CLOCKED), instant, "--db", "fleet.sqlite", *args],
        cwd=cwd,
        env=env(tz),
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert r.returncode == 0, r.stderr
    return r.stdout


def annual_store(cwd: Path, at: str) -> Path:
    """X-1, from the synthetic excerpt the issue names, and one annual inspection at `at`,
    recorded with the clock at that instant: an entry dated after the clock is refused, and
    the leap-day case is dated after this test was written."""
    cwd.mkdir(parents=True, exist_ok=True)
    ok(cwd, "ingest", "X-1", str(LOG))
    at_clock(cwd, at, "UTC0", "record", "inspection", "X-1", "annual inspection",
             "--at-hours", "0", *WHO, "--at", at)  # fmt: skip
    return cwd


def with_battery(cwd: Path) -> Path:
    """BAT-1, in service since 2024-08-15 (its 24-calendar-month life ends 2026-08-31), fitted
    to X-1."""
    ok(cwd, "record", "component", "register", "BAT-1", "--kind", "battery pack",
       "--since", "2024-08-15", *WHO, "--at", "2024-12-31T00:00:00Z")  # fmt: skip
    ok(cwd, "record", "component", "install", "BAT-1", "X-1", *WHO, "--at", "2025-01-02T00:00Z")
    return cwd


@pytest.fixture(scope="module")
def august(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The issue's first store: an annual inspection due by 2026-08-31 and a battery pack
    whose calendar life ends that day."""
    return with_battery(annual_store(tmp_path_factory.mktemp("august"), "2025-08-31T12:00:00Z"))


@pytest.fixture(scope="module")
def september(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The issue's second store: an annual inspection due by 2026-09-30, due soon from 38 days."""
    return annual_store(tmp_path_factory.mktemp("september"), "2025-09-15T12:00:00Z")


class Service:
    """A running `uasw serve` and the file its clock is read from."""

    def __init__(self, base: str, clock_file: Path) -> None:
        self.base = base
        self.clock_file = clock_file

    def at(self, instant: str) -> None:
        self.clock_file.write_text(instant, encoding="ascii")

    def fetch(self, path: str) -> tuple[Message, str]:
        """The answer's headers, read by name whatever their case, and its text."""
        with urllib.request.urlopen(self.base + path, timeout=60) as r:
            return r.headers, r.read().decode("utf-8")

    def get(self, path: str) -> tuple[str | None, Any]:
        """The answer's UASW-Counted-To header, None when it has none, and its JSON."""
        headers, body = self.fetch(path)
        return headers.get(HEADER), json.loads(body)

    def gauges(self) -> dict[str, float]:
        """The series of /metrics that the board and the due items set, zeros left out."""
        _, text = self.fetch("/metrics")
        names = ("uasw_aircraft_by_status{", "uasw_due_items{", "uasw_calendar_counted_to{")
        out = {}
        for line in text.splitlines():
            if line.startswith(names) and float(line.rsplit(" ", 1)[1]):
                out[line.rsplit(" ", 1)[0]] = float(line.rsplit(" ", 1)[1])
        return out


@contextmanager
def serve(cwd: Path, tz: str, instant: str) -> Iterator[Service]:
    """`uasw serve` on the store in `cwd`, on a machine whose zone is `tz`, its clock reading
    `instant` until the test moves it."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    clock_file = cwd / f"clock-{port}.txt"
    clock_file.write_text(instant, encoding="ascii")
    log = (cwd / f"serve-{port}.log").open("w")
    serve_args = ["serve", "--port", str(port), "--fixtures", str(FIXTURES)]
    p = subprocess.Popen(
        [sys.executable, str(CLOCKED), f"@{clock_file}", "--db", "fleet.sqlite", *serve_args],
        cwd=cwd,
        env=env(tz),
        stdout=subprocess.DEVNULL,
        stderr=log,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 120
        while True:
            assert p.poll() is None, (cwd / f"serve-{port}.log").read_text()[-600:]
            try:
                urllib.request.urlopen(base + "/health", timeout=2).close()
                break
            except OSError:
                assert time.monotonic() < deadline, "the service never answered"
                time.sleep(0.2)
        yield Service(base, clock_file)
    finally:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            p.terminate()
        p.wait(30)
        log.close()


def calendar(items: list[dict[str, Any]], subject: str) -> dict[str, Any]:
    (one,) = [i for i in items if i["subject"] == subject and i["basis"] == "calendar"]
    return one


def reading(items: list[dict[str, Any]], subject: str) -> tuple[str, float, str]:
    i = calendar(items, subject)
    return i["state"], i["remaining"], i["message"]


def sent(as_of: str) -> str:
    return "?as_of=" + urllib.parse.quote(as_of)


# ---- CASE 1: a reader east of the server, early in the reader's day --------------------------


@pytest.mark.parametrize("tz", ZONES)
def test_a_read_with_no_as_of_is_not_late_for_a_reader_east_of_the_server(
    august: Path, tz: str
) -> None:
    """The issue's case, on every surface, whatever zone the server is in: at 21:00 UTC on 31
    August it is 02:00 on 1 September at +05:00. The server in UTC or at -05:00 read both
    items due in 0 days and the aircraft serviceable."""
    stamp, header = "2026-08-31T21:00:00Z", counted("2026-09-01", "2026-08-31T21:00:00Z")
    clause = latest("2026-09-01", "2026-08-31")
    annual = ("overdue", -1.0, ANNUAL_OVERDUE + clause)
    pack = ("overdue", -1.0, PACK_PAST + clause)
    with serve(august, tz, "2026-08-31T21:00:00+00:00") as service:
        said, due = service.get("/aircraft/X-1/due")
        assert due["as_of"] == stamp
        assert reading(due["items"], ANNUAL) == annual
        assert reading(due["items"], PACK) == pack
        assert due["status"] == "unserviceable"
        assert sorted(due["status_reasons"]) == sorted([annual[2], pack[2]])
        assert said == header

        said, board = service.get("/aircraft")
        assert said == header
        assert [(a["status"], a["overdue"], a["due_soon"]) for a in board] == [
            ("unserviceable", 2, 0)
        ]
        assert sorted(board[0]["status_reasons"]) == sorted([annual[2], pack[2]])
        said, one = service.get("/aircraft/X-1")
        assert said == header
        assert one == board[0]

        said, fleet = service.get("/fleet/due")
        assert said == header
        assert reading(fleet, ANNUAL) == annual
        assert reading(fleet, PACK) == pack

        said, evidence = service.get("/aircraft/X-1/evidence")
        assert said == header
        assert evidence["as_of"] == stamp
        assert evidence["programme"]["status"] == "unserviceable"
        assert reading(evidence["programme"]["items"], ANNUAL) == annual
        assert reading(evidence["programme"]["items"], PACK) == pack
        headers, page = service.fetch("/aircraft/X-1/evidence.html")
        assert headers.get(HEADER) == header
        assert annual[2] in page and pack[2] in page

        said, cued = service.get("/aircraft/X-1/due?cues=true")
        assert said == header
        assert calendar(cued["items"], ANNUAL)["cue"] == "annual insp 1 day overdue"
        assert calendar(cued["items"], PACK)["cue"] == "BAT-1 past calendar limit 2026-08-31"

        assert service.gauges() == {
            'uasw_aircraft_by_status{status="unserviceable"}': 1.0,
            'uasw_due_items{state="overdue"}': 2.0,
            'uasw_due_items{state="ok"}': 2.0,
            'uasw_calendar_counted_to{date="2026-09-01",utc_offset="+14:00"}': 1.0,
        }

        # The reader's own offset sent: as before, and no header, since the date was sent.
        mine = sent("2026-09-01T02:00:00+05:00")
        as_given = given("2026-09-01", "2026-08-31")
        said, due = service.get("/aircraft/X-1/due" + mine)
        assert said is None
        assert reading(due["items"], ANNUAL) == ("overdue", -1.0, ANNUAL_OVERDUE + as_given)
        assert reading(due["items"], PACK) == ("overdue", -1.0, PACK_PAST + as_given)
        assert due["status"] == "unserviceable"
        for path in ("/aircraft", "/aircraft/X-1", "/fleet/due", "/aircraft/X-1/evidence"):
            assert service.get(path + mine)[0] is None, path
        assert HEADER not in service.fetch("/aircraft/X-1/evidence.html" + mine)[0]


@pytest.mark.parametrize("tz", ZONES)
def test_the_due_soon_threshold_is_not_late_for_a_reader_east_of_the_server(
    september: Path, tz: str
) -> None:
    """An annual inspection due by 2026-09-30 is due soon from 38 days. At 21:00 UTC on 22
    August a reader at +05:00 is on the 23rd, 38 days before; the server in UTC read ok, in 39
    days."""
    soon = "the annual inspection of aircraft X-1 is due by 2026-09-30, in 38 days"
    with serve(september, tz, "2026-08-22T09:59:59+00:00") as service:
        said, due = service.get("/aircraft/X-1/due")
        assert reading(due["items"], ANNUAL) == (
            "ok",
            39.0,
            "the annual inspection of aircraft X-1 is due by 2026-09-30, in 39 days",
        )
        assert service.gauges()['uasw_due_items{state="ok"}'] == 2.0
        assert said == counted("2026-08-22", "2026-08-22T09:59:59Z")
        service.at("2026-08-22T21:00:00+00:00")
        said, due = service.get("/aircraft/X-1/due")
        assert said == counted("2026-08-23", "2026-08-22T21:00:00Z")
        clause = latest("2026-08-23", "2026-08-22")
        assert reading(due["items"], ANNUAL) == ("due_soon", 38.0, soon + clause)
        assert due["status"] == "serviceable"
        assert reading(service.get("/fleet/due")[1], ANNUAL) == ("due_soon", 38.0, soon + clause)
        assert [(a["status"], a["due_soon"]) for a in service.get("/aircraft")[1]] == [
            ("serviceable", 1)
        ]
        assert service.gauges() == {
            'uasw_aircraft_by_status{status="serviceable"}': 1.0,
            'uasw_due_items{state="due_soon"}': 1.0,
            'uasw_due_items{state="ok"}': 1.0,
            'uasw_calendar_counted_to{date="2026-08-23",utc_offset="+14:00"}': 1.0,
        }
        said, due = service.get("/aircraft/X-1/due" + sent("2026-08-23T02:00:00+05:00"))
        assert said is None
        assert reading(due["items"], ANNUAL) == (
            "due_soon",
            38.0,
            soon + given("2026-08-23", "2026-08-22"),
        )


# ---- CASE 2: the mirror, a reader west of the server ----------------------------------------


@pytest.mark.parametrize("tz", ZONES)
def test_a_read_with_no_as_of_west_of_the_server_reads_no_later_than_before(
    august: Path, tz: str
) -> None:
    """At 02:00 UTC on 1 September it is 21:00 on 31 August at -05:00. The read with no
    `as_of` counted to 1 September in every server zone, and still does: 1 day overdue, one
    day early for that reader, never late. The date counted to is the UTC date here, so the
    sentences carry no clause. Then the day's edge: the latest date anywhere changes at 10:00
    UTC, so the read at 09:59:59 on 31 August is the last that counts to the 31st."""
    with serve(august, tz, "2026-09-01T02:00:00+00:00") as service:
        said, due = service.get("/aircraft/X-1/due")
        assert reading(due["items"], ANNUAL) == ("overdue", -1.0, ANNUAL_OVERDUE)
        assert reading(due["items"], PACK) == ("overdue", -1.0, PACK_PAST)
        assert due["status"] == "unserviceable"
        assert [a["status"] for a in service.get("/aircraft")[1]] == ["unserviceable"]
        assert service.gauges() == {
            'uasw_aircraft_by_status{status="unserviceable"}': 1.0,
            'uasw_due_items{state="overdue"}': 2.0,
            'uasw_due_items{state="ok"}': 2.0,
            'uasw_calendar_counted_to{date="2026-09-01",utc_offset="+14:00"}': 1.0,
        }
        assert said == counted("2026-09-01", "2026-09-01T02:00:00Z")
        # The reader's own offset sent: the later of 31 August as given and the UTC date.
        said, due = service.get("/aircraft/X-1/due" + sent("2026-08-31T21:00:00-05:00"))
        assert said is None
        assert reading(due["items"], ANNUAL) == ("overdue", -1.0, ANNUAL_OVERDUE)
        assert due["status"] == "unserviceable"

        service.at("2026-08-31T09:59:59+00:00")
        said, due = service.get("/aircraft/X-1/due")
        assert reading(due["items"], ANNUAL) == ("due_soon", 0.0, ANNUAL_DUE)
        assert reading(due["items"], PACK) == ("due_soon", 0.0, PACK_LAST)
        assert due["status"] == "serviceable"
        assert service.gauges() == {
            'uasw_aircraft_by_status{status="serviceable"}': 1.0,
            'uasw_due_items{state="due_soon"}': 2.0,
            'uasw_due_items{state="ok"}': 2.0,
            'uasw_calendar_counted_to{date="2026-08-31",utc_offset="+14:00"}': 1.0,
        }
        assert said == counted("2026-08-31", "2026-08-31T09:59:59Z")
        service.at("2026-08-31T10:00:00+00:00")
        said, due = service.get("/aircraft/X-1/due")
        assert said == counted("2026-09-01", "2026-08-31T10:00:00Z")
        clause = latest("2026-09-01", "2026-08-31")
        assert reading(due["items"], ANNUAL) == ("overdue", -1.0, ANNUAL_OVERDUE + clause)
        assert reading(due["items"], PACK) == ("overdue", -1.0, PACK_PAST + clause)
        assert due["status"] == "unserviceable"


# ---- CASE 4: the extreme zones, the year's end, a leap day ------------------------------------


@pytest.mark.parametrize(
    ("tz", "done", "due_by", "last", "first_past", "next_day"),
    [
        # the year's end, the server at -12:00
        (
            "AAA12",
            "2025-12-10T12:00:00Z",
            "2026-12-31",
            "2026-12-31T09:59:59",
            "2026-12-31T10:00:00",
            "2027-01-01",
        ),
        # 29 February of a leap year, the server at +12:45
        (
            "AAA-12:45",
            "2027-02-10T12:00:00Z",
            "2028-02-29",
            "2028-02-29T09:59:59",
            "2028-02-29T10:00:00",
            "2028-03-01",
        ),
        # 28 February of a common year, the server at -03:30
        (
            "AAA3:30",
            "2026-02-10T12:00:00Z",
            "2027-02-28",
            "2027-02-28T09:59:59",
            "2027-02-28T10:00:00",
            "2027-03-01",
        ),
        # a 30-day month, the server at +05:45
        (
            "AAA-5:45",
            "2025-04-10T12:00:00Z",
            "2026-04-30",
            "2026-04-30T09:59:59",
            "2026-04-30T10:00:00",
            "2026-05-01",
        ),
        # the server at -11:00
        (
            "AAA11",
            "2025-08-31T12:00:00Z",
            "2026-08-31",
            "2026-08-31T09:59:59",
            "2026-08-31T10:00:00",
            "2026-09-01",
        ),
    ],
)
def test_the_date_counted_to_changes_at_ten_utc_at_every_calendar_edge(
    tmp_path: Path, tz: str, done: str, due_by: str, last: str, first_past: str, next_day: str
) -> None:
    """An annual inspection due by a month's last day, read in the second before and at the
    instant the date at +14:00 becomes the next day, on servers at the extreme offsets."""
    annual_store(tmp_path, done)
    subject = "the annual inspection of aircraft X-1"
    with serve(tmp_path, tz, f"{last}+00:00") as service:
        said, due = service.get("/aircraft/X-1/due")
        assert reading(due["items"], ANNUAL) == (
            "due_soon",
            0.0,
            f"{subject} is due by {due_by}, in 0 days",
        )
        assert due["status"] == "serviceable"
        assert service.gauges()['uasw_aircraft_by_status{status="serviceable"}'] == 1.0
        assert said == counted(due_by, f"{last}Z")

        service.at(f"{first_past}+00:00")
        said, due = service.get("/aircraft/X-1/due")
        assert said == counted(next_day, f"{first_past}Z")
        overdue = f"{subject} was due by {due_by} and is 1 day overdue" + latest(next_day, due_by)
        assert reading(due["items"], ANNUAL) == ("overdue", -1.0, overdue)
        assert due["status"] == "unserviceable"
        assert [a["status"] for a in service.get("/aircraft")[1]] == ["unserviceable"]
        assert service.gauges() == {
            'uasw_aircraft_by_status{status="unserviceable"}': 1.0,
            'uasw_due_items{state="overdue"}': 1.0,
            'uasw_due_items{state="ok"}': 1.0,
            f'uasw_calendar_counted_to{{date="{next_day}",utc_offset="+14:00"}}': 1.0,
        }
        # A reader at -12:00 sending as_of counts to the UTC date, the later of its two.
        far_west = datetime.fromisoformat(f"{first_past}+00:00").astimezone(
            timezone(timedelta(hours=-12))
        )
        said, due = service.get("/aircraft/X-1/due" + sent(far_west.isoformat()))
        assert said is None
        assert reading(due["items"], ANNUAL) == (
            "due_soon",
            0.0,
            f"{subject} is due by {due_by}, in 0 days",
        )


# ---- the gauges follow the date, with no write ------------------------------------------------


def test_the_gauges_are_computed_again_once_the_date_has_changed(august: Path) -> None:
    """The gauges were computed at startup and after a write, never because time passed: an
    item that fell due while the service ran was not in them until the next write. A scrape
    now computes them again once the date they are counted to has changed, and names it."""
    with serve(august, "UTC0", "2026-08-30T12:00:00+00:00") as service:
        soon = {
            'uasw_aircraft_by_status{status="serviceable"}': 1.0,
            'uasw_due_items{state="due_soon"}': 2.0,
            'uasw_due_items{state="ok"}': 2.0,
            'uasw_calendar_counted_to{date="2026-08-31",utc_offset="+14:00"}': 1.0,
        }
        assert service.gauges() == soon
        service.at("2026-08-31T09:59:59+00:00")
        assert service.gauges() == soon
        service.at("2026-09-02T12:00:00+00:00")
        assert service.gauges() == {
            'uasw_aircraft_by_status{status="unserviceable"}': 1.0,
            'uasw_due_items{state="overdue"}': 2.0,
            'uasw_due_items{state="ok"}': 2.0,
            'uasw_calendar_counted_to{date="2026-09-03",utc_offset="+14:00"}': 1.0,
        }
        assert [a["status"] for a in service.get("/aircraft")[1]] == ["unserviceable"]
        assert COUNTED_HELP in service.fetch("/metrics")[1].splitlines()


def test_a_scrape_at_a_new_date_says_so_when_the_store_cannot_be_read(
    august: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The scrape that computes the gauges again reads the store. When the store file has been
    overwritten meanwhile, that scrape is refused with 503 naming the damage, as every route
    that reads the store is, never answered with the gauges of the date before as though they
    were today's. A scrape on the date the gauges were counted to does not read the store."""
    import shutil

    db = tmp_path / "fleet.sqlite"
    shutil.copyfile(august / "fleet.sqlite", db)
    held = [datetime(2026, 8, 30, 12, tzinfo=UTC)]
    monkeypatch.setattr(clock, "_instant", lambda: held[0])
    store = Store(str(db))
    try:
        api = TestClient(create_app(store, write_token=None), client=("127.0.0.1", 50000))
        first = api.get("/metrics")
        assert first.status_code == 200
        assert 'uasw_calendar_counted_to{date="2026-08-31",utc_offset="+14:00"} 1.0' in first.text
        db.write_bytes(b"not a store " * 400)
        same_date = api.get("/metrics")
        assert same_date.status_code == 200
        assert 'uasw_calendar_counted_to{date="2026-08-31",utc_offset="+14:00"} 1.0' in (
            same_date.text
        )
        held[0] = datetime(2026, 9, 2, 12, tzinfo=UTC)
        refused = api.get("/metrics")
        assert refused.status_code == 503, refused.text
        assert refused.json()["detail"].startswith(
            "the store file was changed outside the service and fails SQLite's integrity check"
        )
    finally:
        store.close()


# ---- no reader anywhere reads later than their own date ---------------------------------------

READERS = [-12.0, -11.0, -10.0, -9.5, -5.0, -3.5, -1.0, 0.0, 1.0, 5.0, 5.75, 9.5, 12.75, 14.0]
SERVERS = [0.0, -5.0, 5.0, 14.0, -12.0]
MINUTES = [0, 1, 14, 15, 16, 29, 30, 31, 44, 45, 46, 59]


def test_no_reader_at_any_offset_reads_later_than_their_own_date(
    august: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every hour of the two days around the due date, with the minutes on each side of every
    reader's midnight, on servers in five zones: the read with no `as_of` leaves each calendar
    item exactly as many days as the date at +14:00 does, which is never more than any
    reader's own date leaves, at most two days fewer, and two only west of -10:00. The server's
    zone moves nothing."""
    due_by = date(2026, 8, 31)
    held = [datetime(2026, 8, 31, tzinfo=UTC)]
    zone = [UTC]
    monkeypatch.setattr(clock, "_instant", lambda: held[0])
    monkeypatch.setattr(clock, "local", lambda t, z=None: t.astimezone(z or zone[0]))
    store = Store(str(august / "fleet.sqlite"), reads_only=True)
    api = TestClient(create_app(store, write_token=None), client=("127.0.0.1", 50000))
    early: dict[int, set[float]] = {0: set(), 1: set(), 2: set()}
    points = 0
    for server in SERVERS:
        zone[0] = timezone(timedelta(hours=server))
        for hour in range(48):
            for minute in MINUTES:
                held[0] = datetime(2026, 8, 31, tzinfo=UTC) + timedelta(hours=hour, minutes=minute)
                answer = api.get("/aircraft/X-1/due")
                at_latest = (held[0] + timedelta(hours=14)).date()
                assert answer.headers[HEADER] == counted(
                    at_latest.isoformat(), held[0].strftime("%Y-%m-%dT%H:%M:%SZ")
                )
                due = answer.json()
                left = (due_by - at_latest).days
                for subject in (ANNUAL, PACK):
                    assert calendar(due["items"], subject)["remaining"] == left, held[0]
                assert (due["status"] == "unserviceable") == (left < 0), held[0]
                for reader in READERS:
                    own = (due_by - (held[0] + timedelta(hours=reader)).date()).days
                    assert left <= own, (held[0], reader)
                    early[own - left].add(reader)
                points += 1
    assert points == len(SERVERS) * 48 * len(MINUTES)
    # Exact for part of each day east of -10:00; from -10:00 west, always a day early or two.
    assert early[0] == {r for r in READERS if r > -10.0}
    assert early[1] == set(READERS) - {14.0}  # one day early for part of the day, or all of it
    assert early[2] == {-12.0, -11.0}  # two days early only west of -10:00


def test_the_latest_date_is_the_instant_written_at_plus_fourteen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`clock.latest()` is the clock's instant, unchanged, written at +14:00 whatever the
    machine's zone; its date as given is then the latest local date, and the bound of #174
    takes it."""
    instant = datetime(2026, 8, 31, 10, 0, 0, tzinfo=UTC)
    monkeypatch.setattr(clock, "_instant", lambda: instant)
    monkeypatch.setattr(clock, "local", lambda t, z=None: t.astimezone(z or UTC))
    at = clock.latest()
    assert at == instant and at.utcoffset() == timedelta(hours=14)
    assert at.isoformat() == "2026-09-01T00:00:00+14:00"
    assert counted_to(at) == date(2026, 9, 1)
    monkeypatch.setattr(clock, "_instant", lambda: instant - timedelta(seconds=1))
    assert counted_to(clock.latest()) == date(2026, 8, 31)
    assert clock.now().utcoffset() == timedelta(0)  # the machine's own present is as it was


# ---- which answers say so --------------------------------------------------------------------

COUNTED_ROUTES = {
    "/aircraft",
    "/aircraft/{key}",
    "/aircraft/{key}/due",
    "/aircraft/{key}/evidence",
    "/aircraft/{key}/evidence.html",
    "/fleet/due",
}
# These take `as_of` as the instant that cuts the records and count no calendar item to it.
NOT_COUNTED_ROUTES = {
    "/aircraft/{key}/grounded-flights",
    "/aircraft/{key}/records",
    "/aircraft/{key}/records.html",
    "/fleet/grounded-flights",
    "/fleet/records",
    "/fleet/records.html",
}


def test_every_answer_counted_to_a_date_nobody_sent_names_it(
    august: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The header is on every GET route that counts a calendar item, when no `as_of` is sent,
    and on no other answer; the OpenAPI document says what a read with none counts to, on
    those routes only: a route that sends no header does not say it sends one."""
    monkeypatch.setattr(clock, "_instant", lambda: datetime(2026, 8, 31, 21, tzinfo=UTC))
    store = Store(str(august / "fleet.sqlite"), reads_only=True)
    api = TestClient(create_app(store, write_token=None), client=("127.0.0.1", 50000))
    paths = api.get("/openapi.json").json()["paths"]
    with_as_of = {
        path
        for path, methods in paths.items()
        if any(p["name"] == "as_of" for p in methods.get("get", {}).get("parameters", []))
    }
    assert with_as_of == COUNTED_ROUTES | NOT_COUNTED_ROUTES
    described = {
        path: p["description"]
        for path in with_as_of
        for p in paths[path]["get"]["parameters"]
        if p["name"] == "as_of"
    }
    assert described == {
        **dict.fromkeys(COUNTED_ROUTES, AS_OF_DESCRIPTION),
        **dict.fromkeys(NOT_COUNTED_ROUTES, AS_OF_CUT_DESCRIPTION),
    }
    assert "UTC+14:00" not in AS_OF_CUT_DESCRIPTION and HEADER not in AS_OF_CUT_DESCRIPTION
    header = counted("2026-09-01", "2026-08-31T21:00:00Z")
    mine = sent("2026-09-01T02:00:00+05:00")
    for path in sorted(paths):
        if "get" not in paths[path] or "{entry_id}" in path or "{component_id}" in path:
            continue
        url = path.replace("{key}", "X-1")
        answer = api.get(url)
        assert answer.status_code == 200, path
        assert answer.headers.get(HEADER) == (header if path in COUNTED_ROUTES else None), path
        if path in with_as_of:
            answer = api.get(url + mine)
            assert answer.status_code == 200, path
            assert HEADER not in answer.headers, path


# ---- stores written by earlier versions -------------------------------------------------------


def rows(db: Path) -> list[tuple[Any, ...]]:
    c = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        return list(c.execute("SELECT id, occurred_utc, recorded_utc, record FROM entries"))
    finally:
        c.close()


@pytest.mark.parametrize("written_by", ["0.6.7", "0.6.8"])
def test_a_store_written_by_an_earlier_version_is_read_at_the_bound_and_not_rewritten(
    tmp_path: Path, written_by: str
) -> None:
    """An annual inspection recorded with no `--at` at 21:00 UTC on 2025-08-31. 0.6.7 and
    earlier stored the UTC time alone; 0.6.8, on a +05:00 machine, stores 02:00 on 1 September
    with its offset. Both count from 31 August and fall due by 2026-08-31; the read with no
    `as_of` counts both to the latest date anywhere, and the rows and the file stay as written."""
    ok(tmp_path, "ingest", "X-1", str(LOG))
    record = ["record", "inspection", "X-1", "annual inspection", "--at-hours", "0", *WHO]
    if written_by == "0.6.7":
        ok(tmp_path, *record, "--at", "2025-08-31T21:00:00+00:00")
        occurred = "2025-08-31T21:00:00+00:00"
    else:
        at_clock(tmp_path, "2025-08-31T21:00:00Z", "AAA-5", *record)
        occurred = "2025-09-01T02:00:00+05:00"
    db = tmp_path / "fleet.sqlite"
    before = rows(db)
    assert [r[1] for r in before] == [occurred]
    digest = hashlib.sha256(db.read_bytes()).hexdigest()
    with serve(tmp_path, "UTC0", "2026-08-31T21:00:00+00:00") as service:
        said, due = service.get("/aircraft/X-1/due")
        assert said == counted("2026-09-01", "2026-08-31T21:00:00Z")
        state, left, message = reading(due["items"], ANNUAL)
        assert (state, left) == ("overdue", -1.0)
        assert message.startswith(ANNUAL_OVERDUE)
        assert message.endswith(latest("2026-09-01", "2026-08-31"))
        assert due["status"] == "unserviceable"
        assert service.gauges()['uasw_aircraft_by_status{status="unserviceable"}'] == 1.0
    assert rows(db) == before
    assert hashlib.sha256(db.read_bytes()).hexdigest() == digest


# ---- what does not change: a command on the operator's own machine ----------------------------


@pytest.mark.parametrize(
    ("tz", "state", "left", "clause"),
    [
        ("UTC0", "due_soon", 0.0, ""),
        ("AAA5", "due_soon", 0.0, ""),
        ("AAA-5", "overdue", -1.0, given("2026-09-01", "2026-08-31")),
    ],
)
def test_a_command_still_counts_to_its_own_machine_s_date(
    august: Path, tmp_path: Path, tz: str, state: str, left: float, clause: str
) -> None:
    """`uasw evidence` with no `--as-of` at 21:00 UTC on 31 August: the machine's own date
    (#176), on its own machine, where the reader is. Not the latest date anywhere."""
    out = tmp_path / "pack.html"
    at_clock(august, "2026-08-31T21:00:00Z", tz, "evidence", "X-1", "--out", str(out), "--json")
    pack = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    sentence = (ANNUAL_DUE if state == "due_soon" else ANNUAL_OVERDUE) + clause
    assert reading(pack["programme"]["items"], ANNUAL) == (state, left, sentence)
