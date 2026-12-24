"""A time left out is this machine's present with its UTC offset (issue #176).

With no `--at`, `uasw record` stamped an entry with the time now in UTC, and with no
`--as-of`, `evidence`, `records`, `fleet-records` and `ask` counted to the time now in UTC,
as the service did for a read with no `as_of`. The machine's local date was lost, so the
calendar bound of #174 could not take it: an annual inspection recorded at 22:00 on a month's
last day west of UTC fell due a month late, and a reading early on the 1st east of UTC counted
to the day before. Now the clock is read in one place, `uas_workbench.clock`, and a time left
out carries the machine's offset, so its date as given is the local date and the bound applies.
A UTC machine reads as before.

The cases run real processes, each on a store of its own: `tests/clocked.py` fixes the
instant the clock reads and runs `uas_workbench.service.cli` as `python -m` runs it, and the
TZ environment variable sets the machine's offset (AAA5 is -05:00, AAA-5 is +05:00; DST is
-05:00 with daylight saving at -04:00 from the second Sunday of March to the first Sunday of
November), read by the C runtime at process start on Windows and Linux alike.
"""

from __future__ import annotations

import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).parent
SRC = HERE.parent / "src" / "uas_workbench"
CLOCKED = HERE / "clocked.py"
FIXTURES = HERE / "fixtures"
LOG = next((FIXTURES / "px4").glob("*.ulg"))
WHO = ["--by", "A. Tester, maintenance", "--statement", "work done as described"]
UASW = [sys.executable, "-m", "uas_workbench.service.cli", "--db", "fleet.sqlite"]
WEST, EAST = "AAA5", "AAA-5"
# The switch dates of a zone with daylight saving and no rule given are the C library's own
# default: glibc and the Windows C runtime differ. POSIX lets the rule be written out, and glibc
# keeps it. The Windows C runtime, run on Windows 11 with Python 3.12 and 3.14, switches on this
# rule's dates with the rule written out, with none, and with another rule written out, so the
# short form is kept there (issue #181).
DST = "AAA5BBB" if sys.platform == "win32" else "AAA5BBB,M3.2.0,M11.1.0"

ANNUAL = "the annual inspection of aircraft X-1"
FROM_LOCAL = ", counted from its date as entered, 2025-08-31, the earlier of that and its UTC date, 2025-09-01"  # noqa: E501
TO_LOCAL = ", counted to the computation date as given, 2026-09-01, the later of that and its UTC date, 2026-08-31"  # noqa: E501
TO_LATEST = ", counted to 2026-09-01, the latest local date anywhere (UTC+14:00) as no as_of was sent, the later of that and its UTC date, 2026-08-31"  # noqa: E501
NOT_FITTED = "a life-limited part that has reached its life limit is replaced, not fitted again"


def env(tz: str | None) -> dict[str, str]:
    out = {k: v for k, v in os.environ.items() if k not in ("UASW_WRITE_TOKEN", "TZ")}
    if tz is not None:
        out["TZ"] = tz
    return out


def uasw(cwd: Path, *args: str, tz: str | None = None) -> subprocess.CompletedProcess[str]:
    """One `uasw` command in a process of its own, on the real clock."""
    return subprocess.run(
        [*UASW, *args], cwd=cwd, env=env(tz), capture_output=True, text=True, timeout=180
    )


def at_clock(cwd: Path, instant: str, tz: str, *args: str) -> subprocess.CompletedProcess[str]:
    """One `uasw` command in a process of its own, its clock reading `instant`, its machine
    offset the one TZ gives."""
    return subprocess.run(
        [sys.executable, str(CLOCKED), instant, "--db", "fleet.sqlite", *args],
        cwd=cwd,
        env=env(tz),
        capture_output=True,
        text=True,
        timeout=180,
    )


def ok(r: subprocess.CompletedProcess[str]) -> str:
    assert r.returncode == 0, r.stderr
    return r.stdout


def stored(cwd: Path) -> list[str]:
    """The occurred times of the store's entries, as stored."""
    c = sqlite3.connect(f"file:{(cwd / 'fleet.sqlite').as_posix()}?mode=ro", uri=True)
    try:
        return [row[0] for row in c.execute("SELECT occurred_utc FROM entries ORDER BY id")]
    finally:
        c.close()


def pack(cwd: Path, r: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    ok(r)
    out: dict[str, Any] = json.loads((cwd / "pack.json").read_text(encoding="utf-8"))
    return out


def calendar(p: dict[str, Any], subject: str) -> dict[str, Any]:
    found: list[dict[str, Any]] = [
        i for i in p["programme"]["items"] if i["subject"] == subject and i["basis"] == "calendar"
    ]
    (one,) = found
    return one


def annual_at(cwd: Path, at: str) -> None:
    """X-1 with its log (2026-06-12) and one annual inspection given at `at`."""
    ok(uasw(cwd, "ingest", "X-1", str(LOG)))
    ok(uasw(cwd, "record", "inspection", "X-1", "annual inspection", "--at-hours", "0", *WHO,
            "--at", at))  # fmt: skip


def battery(cwd: Path) -> None:
    """X-1, an annual on record, and BAT-1 in service since 2024-08-15: its 24-calendar-month
    life's last day is 2026-08-31."""
    annual_at(cwd, "2026-06-01T00:00:00Z")
    ok(uasw(cwd, "record", "component", "register", "BAT-1", "--kind", "battery pack",
            "--since", "2024-08-15", *WHO, "--at", "2024-12-31T00:00:00Z"))  # fmt: skip


def evidence(cwd: Path, instant: str, tz: str, *extra: str) -> dict[str, Any]:
    return pack(cwd, at_clock(cwd, instant, tz, "evidence", "X-1", "--out", "pack.html",
                              "--json", *extra))  # fmt: skip


# ---- a record with no --at: the start side ---------------------------------------------------


def test_a_record_with_no_at_keeps_the_machine_offset(tmp_path: Path) -> None:
    """On the real clock: whatever the time, the row keeps the machine's -05:00, where it
    held the UTC time alone."""
    ok(uasw(tmp_path, "ingest", "X-1", str(LOG)))
    before = datetime.now(UTC).replace(microsecond=0)
    ok(uasw(tmp_path, "record", "work-order", "open", "X-1", "--state", "in_work", *WHO, tz=WEST))
    after = datetime.now(UTC)
    (row,) = stored(tmp_path)
    assert row.endswith("-05:00"), row
    assert before <= datetime.fromisoformat(row) <= after


# Case A of the issue. The clock reads 2025-08-31 22:00 at -05:00 (2025-09-01 03:00 UTC).
def test_an_annual_recorded_late_west_of_utc_counts_from_its_local_date(tmp_path: Path) -> None:
    ok(uasw(tmp_path, "ingest", "X-1", str(LOG)))
    ok(at_clock(tmp_path, "2025-09-01T03:00:00Z", WEST, "record", "inspection", "X-1",
                "annual inspection", "--at-hours", "0", *WHO))  # fmt: skip
    assert stored(tmp_path) == ["2025-08-31T22:00:00-05:00"]
    (line,) = ok(uasw(tmp_path, "record", "history", "X-1")).splitlines()
    assert line.startswith("#1 2025-09-01 03:00 inspection.done by A. Tester")
    p = evidence(tmp_path, "2026-09-15T12:00:00Z", "UTC0", "--as-of", "2026-09-15T12:00:00+00:00")
    annual = calendar(p, "the annual inspection")
    assert (annual["state"], annual["remaining"]) == ("overdue", -15.0)
    assert annual["message"] == f"{ANNUAL} was due by 2026-08-31 and is 15 days overdue{FROM_LOCAL}"
    assert p["programme"]["status"] == "unserviceable"


# The mirror: the clock reads 2025-09-01 02:00 at +05:00 (2025-08-31 21:00 UTC). The UTC date
# is already the earlier one, so the reading is the one the UTC time gave.
def test_an_annual_recorded_early_east_of_utc_reads_as_its_utc_date(tmp_path: Path) -> None:
    ok(uasw(tmp_path, "ingest", "X-1", str(LOG)))
    ok(at_clock(tmp_path, "2025-08-31T21:00:00Z", EAST, "record", "inspection", "X-1",
                "annual inspection", "--at-hours", "0", *WHO))  # fmt: skip
    assert stored(tmp_path) == ["2025-09-01T02:00:00+05:00"]
    p = evidence(tmp_path, "2026-09-15T12:00:00Z", "UTC0", "--as-of", "2026-09-15T12:00:00+00:00")
    annual = calendar(p, "the annual inspection")
    assert (annual["state"], annual["remaining"]) == ("overdue", -15.0)
    assert annual["message"] == f"{ANNUAL} was due by 2026-08-31 and is 15 days overdue"


# ---- a reading with no --as-of: the end side -----------------------------------------------


# Case B of the issue. The clock reads 2026-09-01 02:00 at +05:00 (2026-08-31 21:00 UTC).
def test_an_annual_read_early_east_of_utc_counts_to_the_local_date(tmp_path: Path) -> None:
    annual_at(tmp_path, "2025-08-31T12:00:00+00:00")
    p = evidence(tmp_path, "2026-08-31T21:00:00Z", EAST)
    assert p["as_of"] == "2026-08-31T21:00:00Z"
    annual = calendar(p, "the annual inspection")
    assert (annual["state"], annual["remaining"]) == ("overdue", -1.0)
    assert annual["message"] == f"{ANNUAL} was due by 2026-08-31 and is 1 day overdue{TO_LOCAL}"
    assert p["programme"]["status"] == "unserviceable"


# The mirror: the clock reads 2026-08-31 23:30 at -05:00 (2026-09-01 04:30 UTC). The UTC date
# is already the later one, so the reading is the one the UTC time gave.
def test_an_annual_read_late_west_of_utc_reads_as_its_utc_date(tmp_path: Path) -> None:
    annual_at(tmp_path, "2025-08-31T12:00:00+00:00")
    annual = calendar(evidence(tmp_path, "2026-09-01T04:30:00Z", WEST), "the annual inspection")
    assert (annual["state"], annual["remaining"]) == ("overdue", -1.0)
    assert annual["message"] == f"{ANNUAL} was due by 2026-08-31 and is 1 day overdue"


@pytest.mark.parametrize(
    ("instant", "tz", "message"),
    [
        # East of UTC early on the day after the life's last day: it had read "0 days left".
        (
            "2026-08-31T21:00:00Z",
            EAST,
            "battery pack BAT-1 on aircraft X-1 passed its 24-calendar-month life limit on "
            "2026-08-31" + TO_LOCAL,
        ),
        # West of UTC late on the last day: the UTC date is the later one already.
        (
            "2026-09-01T04:30:00Z",
            WEST,
            "battery pack BAT-1 on aircraft X-1 passed its 24-calendar-month life limit on "
            "2026-08-31",
        ),
    ],
)
def test_a_battery_life_read_with_no_as_of_counts_to_the_later_date(
    tmp_path: Path, instant: str, tz: str, message: str
) -> None:
    battery(tmp_path)
    ok(uasw(tmp_path, "record", "component", "install", "BAT-1", "X-1", *WHO,
            "--at", "2025-01-01T00:00:00Z"))  # fmt: skip
    p = evidence(tmp_path, instant, tz)
    life = calendar(p, "battery pack BAT-1")
    assert (life["state"], life["remaining"], life["message"]) == ("overdue", -1.0, message)
    assert p["programme"]["status"] == "unserviceable"


# The due-soon threshold: an annual done 2025-09-15 is due by 2026-09-30, 380 days, so it is due
# soon from 38 days left. The clock reads 2026-08-23 02:00 at +05:00 (2026-08-22 21:00 UTC),
# where the UTC date left 39 days, not yet due soon.
def test_the_due_soon_threshold_counts_to_the_local_date(tmp_path: Path) -> None:
    annual_at(tmp_path, "2025-09-15T12:00:00+00:00")
    annual = calendar(evidence(tmp_path, "2026-08-22T21:00:00Z", EAST), "the annual inspection")
    assert (annual["state"], annual["remaining"]) == ("due_soon", 38.0)
    assert annual["message"] == (
        f"{ANNUAL} is due by 2026-09-30, in 38 days, counted to the computation date as given, "
        "2026-08-23, the later of that and its UTC date, 2026-08-22"
    )


# ---- an install with no --at: checked to the later date ----------------------------------------


@pytest.mark.parametrize(
    ("instant", "tz", "detail"),
    [
        # East of UTC early on 2026-09-01 (+05:00): main fitted it on its UTC date, 2026-08-31.
        (
            "2026-08-31T21:30:00Z",
            EAST,
            "BAT-1 cannot be fitted to X-1 at 2026-08-31 21:30 UTC: its 24-calendar-month life "
            "limit ended on 2026-08-31, and this install's date as entered is 2026-09-01, the "
            f"later of that and its UTC date, 2026-08-31; {NOT_FITTED}",
        ),
        # West of UTC late on 2026-08-31 (-05:00): refused on its UTC date already.
        (
            "2026-09-01T03:30:00Z",
            WEST,
            "BAT-1 cannot be fitted to X-1 at 2026-09-01 03:30 UTC: its 24-calendar-month life "
            f"limit ended on 2026-08-31; {NOT_FITTED}",
        ),
    ],
)
def test_an_install_with_no_at_is_checked_to_the_later_date(
    tmp_path: Path, instant: str, tz: str, detail: str
) -> None:
    battery(tmp_path)
    r = at_clock(tmp_path, instant, tz, "record", "component", "install", "BAT-1", "X-1", *WHO)
    assert (r.returncode, r.stdout, r.stderr.strip()) == (1, "", f"refused (409): {detail}")
    assert len(stored(tmp_path)) == 2  # the annual and the register: nothing written


def test_an_install_with_no_at_on_the_life_s_last_day_is_fitted(tmp_path: Path) -> None:
    battery(tmp_path)
    ok(at_clock(tmp_path, "2026-08-31T12:00:00Z", EAST, "record", "component", "install",
                "BAT-1", "X-1", *WHO))  # fmt: skip
    assert stored(tmp_path)[-1] == "2026-08-31T17:00:00+05:00"


# ---- the other read commands and the service --------------------------------------------------


@pytest.mark.parametrize("command", ["records", "fleet-records"])
def test_the_records_summaries_read_at_the_clock_s_instant(tmp_path: Path, command: str) -> None:
    """They hold no calendar item: their computation date is the clock's instant, shown in UTC."""
    annual_at(tmp_path, "2025-08-31T12:00:00+00:00")
    args = [command, "X-1"] if command == "records" else [command]
    ok(at_clock(tmp_path, "2026-08-31T21:00:00Z", EAST, *args, "--out", "s.html", "--json"))
    summary = json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))
    assert summary["as_of"] == "2026-08-31T21:00:00Z"


def test_ask_with_no_as_of_asks_at_the_machine_s_present(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`uasw ask` passes the clock's present, offset and all, to the assistant, whose tools
    send it to the service as given (since #175)."""
    import uas_workbench.assistant as assistant
    from uas_workbench import clock
    from uas_workbench.assistant import RefusedCall
    from uas_workbench.assistant.tools import resolve
    from uas_workbench.service import cli

    plus5 = timezone(timedelta(hours=5))
    monkeypatch.setattr(clock, "_instant", lambda: datetime(2026, 8, 31, 21, tzinfo=UTC))
    monkeypatch.setattr(clock, "local", lambda t, zone=None: t.astimezone(zone or plus5))
    seen: list[datetime] = []

    def ask(question: str, **kw: Any) -> Any:
        seen.append(kw["as_of"])
        raise RefusedCall(503, "stopped here, the model is not run")

    monkeypatch.setattr(assistant, "ask", ask)
    monkeypatch.setattr(assistant, "OllamaBackend", lambda *a, **kw: None)
    monkeypatch.setattr(assistant, "service_caller", lambda url: None)
    with pytest.raises(SystemExit):
        cli.main(["ask", "is X-1 serviceable?"])
    capsys.readouterr()
    assert seen == [datetime(2026, 9, 1, 2, tzinfo=plus5)]
    assert seen[0].utcoffset() == timedelta(hours=5)
    _, query = resolve("aircraft_due", {"key": "X-1"}, seen[0])
    assert query["as_of"] == "2026-09-01T02:00:00+05:00"


def test_the_page_build_counts_to_the_machine_s_local_date(tmp_path: Path) -> None:
    """The seeded fleet built into the page at 2026-11-30 21:00 UTC: on a +05:00 machine it is
    2026-12-01 there, so every calendar item has one day less left; nothing else moves."""
    ok(uasw(tmp_path, "seed", "--fixtures", str(FIXTURES)))
    left: dict[str, dict[tuple[str, str, str], Any]] = {}
    for tz in ("UTC0", EAST):
        ok(at_clock(tmp_path, "2026-11-30T21:00:00Z", tz, "export-static", "--out", tz))
        data = json.loads((tmp_path / tz / "fleet.json").read_text(encoding="utf-8"))
        left[tz] = {
            (a["key"], i["subject"], i["basis"]): i["remaining"]
            for a in data["aircraft"]
            for i in a["due"]["items"]
        }
    utc, east = left["UTC0"], left[EAST]
    assert utc.keys() == east.keys()
    days = [k for k in utc if k[2] == "calendar" and isinstance(utc[k], float)]
    assert len(days) >= 10
    assert {k: utc[k] - east[k] for k in days} == dict.fromkeys(days, 1.0)
    assert {k: v for k, v in east.items() if k not in days} == {
        k: v for k, v in utc.items() if k not in days
    }


@pytest.fixture
def served_east(tmp_path: Path) -> Iterator[str]:
    """`uasw serve`, its clock at 2026-08-31 21:00 UTC on a +05:00 machine (2026-09-01 02:00
    local), on a store holding X-1 with an annual of 2025-08-31."""
    annual_at(tmp_path, "2025-08-31T12:00:00+00:00")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    log = (tmp_path / "serve.log").open("w")
    serve = ["serve", "--port", str(port), "--fixtures", str(FIXTURES)]
    p = subprocess.Popen(
        [sys.executable, str(CLOCKED), "2026-08-31T21:00:00Z", "--db", "fleet.sqlite", *serve],
        cwd=tmp_path,
        env={k: v for k, v in env(EAST).items() if k != "UASW_FIXTURES"},
        stdout=subprocess.DEVNULL,
        stderr=log,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 120
        while True:
            assert p.poll() is None, (tmp_path / "serve.log").read_text()[-600:]
            try:
                urllib.request.urlopen(base + "/health", timeout=2).close()
                break
            except OSError:
                assert time.monotonic() < deadline, "the service never answered"
                time.sleep(0.2)
        yield base
    finally:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            p.terminate()
        p.wait(30)
        log.close()


def get(base: str, path: str) -> Any:
    with urllib.request.urlopen(base + path, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def test_a_service_read_with_no_as_of_counts_to_the_latest_local_date(served_east: str) -> None:
    """Until issue #179 this read counted to the server's own local date and said "the
    computation date as given". It now counts to the date at UTC+14:00, here the same date,
    2026-09-01, and the sentence says which date that is and why."""
    due = get(served_east, "/aircraft/X-1/due")
    assert due["as_of"] == "2026-08-31T21:00:00Z"
    (annual,) = [i for i in due["items"] if i["subject"] == "the annual inspection"]
    assert (annual["state"], annual["remaining"]) == ("overdue", -1.0)
    assert annual["message"] == f"{ANNUAL} was due by 2026-08-31 and is 1 day overdue{TO_LATEST}"
    assert due["status"] == "unserviceable"
    assert get(served_east, "/aircraft/X-1")["status"] == "unserviceable"
    assert [a["status"] for a in get(served_east, "/aircraft")] == ["unserviceable"]
    p = get(served_east, "/aircraft/X-1/evidence")
    assert (p["as_of"], p["programme"]["status"]) == ("2026-08-31T21:00:00Z", "unserviceable")


# ---- daylight saving: the instant stored is the instant the clock read --------------------------


@pytest.mark.parametrize(
    ("instant", "row"),
    [
        ("2026-11-01T05:30:00Z", "2026-11-01T01:30:00-04:00"),  # the repeated hour, first time
        ("2026-11-01T06:30:00Z", "2026-11-01T01:30:00-05:00"),  # the repeated hour, again
        ("2026-03-08T06:59:00Z", "2026-03-08T01:59:00-05:00"),  # the minute before the gap
        ("2026-03-08T07:00:00Z", "2026-03-08T03:00:00-04:00"),  # 02:00 to 02:59 never shown
    ],
)
def test_a_record_in_a_daylight_saving_change_keeps_the_clock_s_instant(
    tmp_path: Path, instant: str, row: str
) -> None:
    ok(uasw(tmp_path, "ingest", "X-1", str(LOG)))
    ok(at_clock(tmp_path, instant, DST, "record", "work-order", "open", "X-1", "--state",
                "in_work", *WHO))  # fmt: skip
    assert stored(tmp_path) == [row]
    assert datetime.fromisoformat(row) == datetime.fromisoformat(instant)


class _Eastern(tzinfo):
    """-05:00, and -04:00 from 2026-03-08 07:00 UTC to 2026-11-01 06:00 UTC: the rule DST
    gives that year, written out so that no time zone database is needed."""

    START, END = datetime(2026, 3, 8, 7), datetime(2026, 11, 1, 6)

    def fromutc(self, dt: datetime) -> datetime:
        utc = dt.replace(tzinfo=None)
        off = timedelta(hours=-4 if self.START <= utc < self.END else -5)
        return (utc + off).replace(tzinfo=timezone(off))

    def utcoffset(self, dt: datetime | None) -> timedelta:
        raise NotImplementedError

    def dst(self, dt: datetime | None) -> timedelta:
        raise NotImplementedError

    def tzname(self, dt: datetime | None) -> str:
        return "eastern"


def test_the_seam_writes_each_instant_with_the_offset_in_force_at_it() -> None:
    from uas_workbench import clock

    zone = _Eastern()
    start = datetime(2026, 11, 1, 4, 0, tzinfo=UTC)  # 00:00 -04:00, two hours before the change
    seen = []
    for minutes in range(0, 4 * 60, 15):
        instant = start + timedelta(minutes=minutes)
        local = clock.local(instant, zone)
        assert local == instant  # the same instant, whatever offset it is written with
        seen.append(local.isoformat())
    assert seen.count("2026-11-01T01:30:00-04:00") == seen.count("2026-11-01T01:30:00-05:00") == 1
    spring = [clock.local(datetime(2026, 3, 8, 6, 59, tzinfo=UTC) + timedelta(minutes=m), zone)
              for m in range(0, 120)]  # fmt: skip
    assert not [t for t in spring if t.hour == 2]  # the skipped hour is never written


def test_now_is_the_clock_s_instant_in_the_machine_s_zone(monkeypatch: pytest.MonkeyPatch) -> None:
    from uas_workbench import clock

    instant = datetime(2026, 8, 31, 21, 0, 0, 123456, tzinfo=UTC)
    monkeypatch.setattr(clock, "_instant", lambda: instant)
    now = clock.now()
    assert now == instant and now.utcoffset() == instant.astimezone().utcoffset()


# ---- one seam: no other read of the clock ----------------------------------------------------

CLOCK_READ = re.compile(
    r"datetime\.now\(|\.utcnow\(|\btime\.time\(|\.today\(|\blocaltime\(|\bgmtime\(|\btime_ns\("
)
SURFACES = [
    "service/cli.py",
    "service/app.py",
    "service/static_export.py",
    "service/journal.py",
    "evidence/pack.py",
    "evidence/records.py",
    "evidence/fleet_records.py",
    "census/cli.py",
]


def test_the_clock_is_read_in_one_place_and_every_surface_reads_it_there() -> None:
    files = sorted(SRC.rglob("*.py"))
    assert len(files) > 40
    reads = [
        f"{f.relative_to(SRC)}:{n}"
        for f in files
        if f.name != "clock.py" or f.parent != SRC
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
        if CLOCK_READ.search(line)
    ]
    assert reads == []
    by_name = [
        f"{f.relative_to(SRC)}"
        for f in files
        if re.search(
            r"from\s+\S*clock\s+import\s+[^\n]*\b(now|_instant|local)\b", f.read_text("utf-8")
        )
    ]
    assert by_name == []  # read through the module, so that fixing the seam fixes every surface
    for surface in SURFACES:
        assert "clock.now()" in (SRC / surface).read_text(encoding="utf-8"), surface
    seam = (SRC / "clock.py").read_text(encoding="utf-8")
    assert len(CLOCK_READ.findall(seam)) == 1
