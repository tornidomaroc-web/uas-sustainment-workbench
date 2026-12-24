"""FastAPI application over a Store: aircraft, flights, reconciliation, ingest, metrics."""

from __future__ import annotations

import dataclasses
import gc
import logging
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any, Protocol

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, ConfigDict, Field
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from uas_workbench import __version__, clock
from uas_workbench.fleet import FleetConfig, load_config
from uas_workbench.fleet.model import Aircraft
from uas_workbench.flight import Reconciliation, is_known, reconcile
from uas_workbench.flight.ardupilot import read_dataflash
from uas_workbench.flight.codec import record_to_json
from uas_workbench.flight.px4 import read_ulog
from uas_workbench.flight.record import FlightRecord
from uas_workbench.ledger import NOTE, Entry, LedgerError, UnreadableRecord, append, entry_to_json
from uas_workbench.life import Board, Component, DueList, board, due_list
from uas_workbench.life.cue import item_cue, reason_cues, status_cue
from uas_workbench.life.engine import counted
from uas_workbench.life.grounded import KIND as GROUNDED_KIND
from uas_workbench.life.grounded import GroundedFlight, GroundedFlights, grounded_flights
from uas_workbench.life.model import counted_to, in_utc

from .limits import FORM_ALLOWANCE, max_log_mib, too_large
from .observability import (
    AIRCRAFT_BY_STATUS,
    CALENDAR_COUNTED_TO,
    DUE_ITEMS,
    FINDINGS,
    FLIGHTS_STORED,
    HTTP_LATENCY,
    HTTP_REQUESTS,
)
from .store import DuplicateFlight, Store, StoreBusy, StoreDamaged

logger = logging.getLogger("uasw.http")

DESCRIPTION = """Flight records per aircraft from PX4 and ArduPilot logs, reconciliation of
logged flight time against the autopilot's own lifetime counter, and the component life,
inspection due list and board state computed from them.

Maintenance is an append-only ledger (`/entries`): what a person states, when, and in what
words; a correction supersedes with a reason and the history stays. Every entry says that
the workbench does not certify airworthiness or return to service. Writes need the token in
`UASW_WRITE_TOKEN`, or come from this machine when none is set.

Every value a log cannot support is returned as `{"unknown": "<reason>"}`, never as zero.
Every record and aircraft carries `synthetic`: the demo fleet is generated from a seed; the
two real showcase aircraft are excerpts of public, licensed logs. Board states use civil
vocabulary only and are computed, never stored; every state but serviceable carries its
reasons as full sentences. Limits and intervals come from `fleet.toml`, each with its public
civil source. Civil fleet sustainment only; see the repository's scope and non-goals."""


# ---- response models -------------------------------------------------------------------


class UnknownOut(BaseModel):
    unknown: str


class FaultEventOut(BaseModel):
    t_s: float
    kind: str
    detail: str


class LifetimeOut(BaseModel):
    at_boot_s: float
    last_seen_s: float
    last_seen_at_s: float


class FlightOut(BaseModel):
    source: str
    log_ref: str
    licence: str
    attribution: str
    firmware: str
    log_span_s: float
    aircraft_key: str | UnknownOut
    utc_start: datetime | UnknownOut
    flight_time_s: float | UnknownOut
    arm_cycles: int | UnknownOut
    landings: int | UnknownOut
    battery_mah: float | UnknownOut
    battery_wh: float | UnknownOut
    fault_events: list[FaultEventOut] | UnknownOut
    boot_count: int | UnknownOut
    lifetime: LifetimeOut | UnknownOut
    synthetic: bool


class AircraftOut(BaseModel):
    key: str
    label: str
    source: str
    synthetic: bool
    licence: str
    attribution: str
    status: str | UnknownOut  # computed board state, civil vocabulary
    status_reasons: list[str]  # full sentences; empty when serviceable or with no record
    overdue: int  # due items past their limit, tolerance included
    due_soon: int
    flights: int
    flight_time_known_s: float
    findings: int


class DueItemOut(BaseModel):
    aircraft_key: str
    subject: str
    component_id: str | None
    basis: str
    unit: str
    used: float | UnknownOut  # not known when state is "unknown"
    limit: float
    remaining: float | UnknownOut
    tolerance: float
    state: str  # ok, due_soon, overdue_within_tolerance, overdue, unknown
    source: str
    message: str
    synthetic: bool


class DueOut(BaseModel):
    aircraft_key: str
    synthetic: bool
    as_of: datetime
    status: str | UnknownOut
    status_reasons: list[str]
    time_in_service_s: float | UnknownOut
    items: list[DueItemOut]
    notes: list[str]


# With `cues=true`, the same responses with a short cue beside every sentence (life/cue.py):
# at most 40 characters, from the same data, never stronger or weaker than the sentence. The
# plain models forbid extra fields, so a response is one shape or the other, never a mix,
# and without the option the bytes are exactly what they were before cues existed.
for _model in (AircraftOut, DueItemOut, DueOut):
    _model.model_config = ConfigDict(extra="forbid")


class DueItemCueOut(DueItemOut):
    cue: str


class AircraftCueOut(AircraftOut):
    status_cue: str
    status_cues: list[str]  # one per status reason, in the same order


class DueCueOut(DueOut):
    status_cue: str
    status_cues: list[str]
    items: list[DueItemCueOut]  # type: ignore[assignment]


class GroundedFlightOut(BaseModel):
    """A logged flight that started while the records show the aircraft grounded."""

    model_config = ConfigDict(extra="forbid")

    aircraft_key: str
    kind: str  # "flight_while_grounded"
    log_ref: str
    utc_start: datetime
    status: str  # the board state at the log's start: unserviceable, in maintenance or AOG
    status_reasons: list[str]  # what grounded the aircraft at that instant, worst first
    message: str
    synthetic: bool


class GroundedFlightCueOut(GroundedFlightOut):
    cue: str
    cause_cues: list[str]  # one per status reason, in the same order


class NotJudgedOut(BaseModel):
    log_ref: str
    utc_start: datetime | UnknownOut
    why: str


class GroundedFlightsOut(BaseModel):
    aircraft_key: str
    synthetic: bool
    as_of: datetime
    logs: int  # the logs that had ended by as_of
    judged: int  # those whose flight started in a known state
    findings: list[GroundedFlightCueOut | GroundedFlightOut]
    not_judged: list[NotJudgedOut]


class FleetGroundedOut(BaseModel):
    as_of: datetime
    logs: int
    judged: int
    not_judged: int
    findings: list[GroundedFlightCueOut | GroundedFlightOut]  # in the order the logs started


class EntryIn(BaseModel):
    """A maintenance ledger entry as a person states it. Never edited once appended."""

    subject: str = Field(min_length=1, description="an aircraft key or a component id")
    kind: str = Field(min_length=1)
    occurred_utc: datetime = Field(description="when the event happened")
    entered_by: str = Field(min_length=1, description="the person's name and role, as typed")
    statement: str = Field(default="", description="what was done, in the person's words")
    details: dict[str, Any] = Field(default_factory=dict)
    supersedes: int | None = Field(default=None, description="the entry this one corrects")
    reason: str | None = Field(default=None, description="why; required with supersedes")


class EntryOut(BaseModel):
    id: int
    subject: str
    kind: str
    occurred_utc: datetime
    recorded_utc: datetime
    entered_by: str
    statement: str
    details: dict[str, Any]
    supersedes: int | None
    reason: str | None
    synthetic: bool
    superseded_by: int | None
    note: str


class InstallationOut(BaseModel):
    aircraft_key: str
    from_utc: datetime
    to_utc: datetime | None


class ComponentOut(BaseModel):
    id: str
    kind: str
    in_service_since: str
    hours_s_before: float
    cycles_before: int
    installations: list[InstallationOut]
    installed_on: str | None
    synthetic: bool
    entries: list[EntryOut] = []


class CoverageOut(BaseModel):
    log_ref: str
    next_log_ref: str
    unlogged_s: float
    boots_between: int | UnknownOut


class FindingOut(BaseModel):
    aircraft_key: str
    log_ref: str
    kind: str
    seconds: float
    message: str
    synthetic: bool


class ReconcileOut(BaseModel):
    aircraft_key: str
    synthetic: bool
    tolerance_s: float
    coverage: list[CoverageOut]
    findings: list[FindingOut]
    unchecked: dict[str, str]


class JournalBreakOut(BaseModel):
    seq: int  # the first bad sequence number
    kind: str  # sequence, duplicate, previous_hash, missing_row, content, link_hash, unjournaled
    detail: str


class JournalMigrationOut(BaseModel):
    """The note a store written by 0.5.x was journaled with when first opened by this version:
    the rows before it are linked as found, so the history before it is not tamper-evident."""

    seq: int
    recorded_utc: str
    flights: int
    entries: int
    note: str


class JournalVerifyOut(BaseModel):
    """The write journal walked from its first link, every hash recomputed from the rows as
    they are now. `ok` says the records are unchanged since the head, never that they are
    true. With `head`, also whether that earlier head is in the chain: a truncated or
    recomputed chain verifies alone and fails there."""

    ok: bool
    head: str
    length: int
    broken: JournalBreakOut | None
    given: str | None
    given_at: int | None
    migration: JournalMigrationOut | None
    line: str


# ---- views shared with the static export -----------------------------------------------


def _maybe(value: Any) -> Any:
    return value if is_known(value) else {"unknown": value.reason}


def flight_view(record: FlightRecord) -> FlightOut:
    return FlightOut.model_validate(record_to_json(record))


def flights_until(
    records: Sequence[FlightRecord], as_of: datetime | None
) -> Sequence[FlightRecord]:
    """The flight records whose logs had ended by `as_of`; one with no UTC start counts
    whenever. The life engine's own rule (life.engine.counted): a log is a file that exists
    once it is closed, and its flight counts from then."""
    return [r for r in records if counted(r, as_of)]


def reconcile_view(
    store: Store, aircraft: Aircraft, config: FleetConfig, as_of: datetime | None = None
) -> tuple[Reconciliation, ReconcileOut]:
    result = reconcile(
        flights_until(store.flights(aircraft.key), as_of),
        aircraft_key=aircraft.key,
        tolerance_s=config.tolerance_s,
    )
    out = ReconcileOut(
        aircraft_key=aircraft.key,
        synthetic=aircraft.synthetic,
        tolerance_s=config.tolerance_s,
        coverage=[
            CoverageOut(
                log_ref=c.log_ref,
                next_log_ref=c.next_log_ref,
                unlogged_s=c.unlogged_s,
                boots_between=_maybe(c.boots_between),
            )
            for c in result.coverage
        ],
        findings=[
            FindingOut(
                aircraft_key=f.aircraft_key,
                log_ref=f.log_ref,
                kind=f.kind,
                seconds=f.seconds,
                message=f.message,
                synthetic=aircraft.synthetic,
            )
            for f in result.findings
        ],
        unchecked=dict(result.unchecked),
    )
    return result, out


DUE_ORDER = {"overdue": 0, "unknown": 1, "overdue_within_tolerance": 2, "due_soon": 3, "ok": 4}


def _rank(state: str, remaining: Any, limit: float) -> tuple[int, float]:
    """Worst first: by state, then by the share of the limit left; not known sorts first."""
    share = remaining / (limit or 1) if isinstance(remaining, int | float) else 0.0
    return DUE_ORDER[state], share


def due_view(
    store: Store, aircraft: Aircraft, config: FleetConfig, as_of: datetime | None = None
) -> tuple[DueList, Board, DueOut]:
    """The due list and board state of one aircraft at `as_of` (default: now).

    The records are folded from the entries that had occurred by `as_of`, and only the
    flights whose logs had ended by then count; see uas_workbench.ledger.project.
    """
    at = as_of or clock.now()
    due = due_list(
        aircraft.key,
        maintenance=store.maintenance(aircraft.key, at),
        components=store.components(at),
        flights_of=store.flights,
        policy=config.life,
        as_of=at,
        tolerance_s=config.tolerance_s,
    )
    state = board(due)
    items = sorted(due.items, key=lambda i: _rank(i.state, i.remaining, i.limit))
    out = DueOut(
        aircraft_key=aircraft.key,
        synthetic=aircraft.synthetic,
        as_of=due.as_of,  # the instant, in UTC
        status=_maybe(state.status),
        status_reasons=list(state.reasons),
        time_in_service_s=_maybe(due.time_in_service_s),
        items=[
            DueItemOut(
                **{
                    **dataclasses.asdict(i),
                    "used": _maybe(i.used),
                    "remaining": _maybe(i.remaining),
                    "synthetic": aircraft.synthetic,
                }
            )
            for i in items
        ],
        notes=list(due.notes),
    )
    return due, state, out


def due_cued(due: DueList, state: Board, out: DueOut) -> DueCueOut:
    """The same due list with a cue beside every item and every reason."""
    by_message = {i.message: i for i in due.items}
    return DueCueOut(
        **out.model_dump(exclude={"items"}),
        status_cue=status_cue(state.status),
        status_cues=list(reason_cues(due, state)),
        items=[
            DueItemCueOut(
                **i.model_dump(), cue=item_cue(by_message[i.message], due.day or due.as_of)
            )
            for i in out.items
        ],
    )


def aircraft_view(
    store: Store,
    aircraft: Aircraft,
    config: FleetConfig,
    as_of: datetime | None = None,
    unsent: datetime | None = None,
) -> AircraftOut:
    """One line of the board at `as_of` (default: now): state, reasons, counts. With no
    `as_of`, every stored flight counts, and the due list is computed at `unsent` (default:
    this machine's present)."""
    return _aircraft_views(store, aircraft, config, as_of, unsent)[0]


def aircraft_cued(
    store: Store,
    aircraft: Aircraft,
    config: FleetConfig,
    as_of: datetime | None = None,
    unsent: datetime | None = None,
) -> AircraftCueOut:
    """The board line with the state and each reason cued."""
    row, due, state = _aircraft_views(store, aircraft, config, as_of, unsent)
    return AircraftCueOut(
        **row.model_dump(),
        status_cue=status_cue(state.status),
        status_cues=list(reason_cues(due, state)),
    )


def _aircraft_views(
    store: Store,
    aircraft: Aircraft,
    config: FleetConfig,
    as_of: datetime | None = None,
    unsent: datetime | None = None,
) -> tuple[AircraftOut, DueList, Board]:
    records = flights_until(store.flights(aircraft.key), as_of)
    result, _ = reconcile_view(store, aircraft, config, as_of)
    due_list_, state, due = due_view(store, aircraft, config, as_of or unsent)
    return _aircraft_row(aircraft, records, result, state, due), due_list_, state


def _aircraft_row(
    aircraft: Aircraft,
    records: Sequence[FlightRecord],
    result: Reconciliation,
    state: Board,
    due: DueOut,
) -> AircraftOut:
    return AircraftOut(
        key=aircraft.key,
        label=aircraft.label,
        source=aircraft.source,
        synthetic=aircraft.synthetic,
        licence=aircraft.licence,
        attribution=aircraft.attribution,
        status=_maybe(state.status),
        status_reasons=list(state.reasons),
        overdue=sum(i.state in ("overdue", "overdue_within_tolerance") for i in due.items),
        due_soon=sum(i.state == "due_soon" for i in due.items),
        flights=len(records),
        flight_time_known_s=round(
            sum(r.flight_time_s for r in records if is_known(r.flight_time_s)), 1
        ),
        findings=len(result.findings),
    )


def entry_view(store: Store, entry: Entry) -> EntryOut:
    """An entry as the API, the reports and the export show it: its times in UTC. The store
    keeps the time it occurred as given, offset included (issue #174)."""
    superseded_by = store.projection().superseded_by
    shown = dataclasses.replace(entry, occurred_utc=in_utc(entry.occurred_utc))
    data = {k: v for k, v in entry_to_json(shown).items() if k != "id"}
    return EntryOut(
        id=entry.id or 0,
        superseded_by=superseded_by.get(entry.id or -1),
        note=NOTE,
        **data,
    )


def entries_about(store: Store, aircraft_key: str) -> list[Entry]:
    """The aircraft's own entries plus the component installs and removals that name it,
    in the order they occurred: what a maintenance lead reads as the aircraft's history."""
    own = list(store.entries(aircraft_key))
    moves = [
        e
        for e in store.entries()
        if e.kind in ("component.install", "component.remove")
        and e.details.get("aircraft_key") == aircraft_key
    ]
    return sorted(own + moves, key=lambda e: (e.occurred_utc, e.id or 0))


def component_view(store: Store, c: Component, with_entries: bool = False) -> ComponentOut:
    on = [i for i in c.installations if i.to_utc is None]
    return ComponentOut(
        id=c.id,
        kind=c.kind,
        in_service_since=c.in_service_since.isoformat(),
        hours_s_before=c.hours_s_before,
        cycles_before=c.cycles_before,
        installations=[
            InstallationOut(
                aircraft_key=i.aircraft_key,
                from_utc=in_utc(i.from_utc),
                to_utc=in_utc(i.to_utc) if i.to_utc is not None else None,
            )
            for i in c.installations
        ],
        installed_on=on[-1].aircraft_key if on else None,
        synthetic=c.synthetic,
        entries=[entry_view(store, e) for e in store.entries(c.id)] if with_entries else [],
    )


def fleet_due(store: Store, config: FleetConfig, as_of: datetime | None = None) -> list[DueItemOut]:
    """Every due-soon and overdue item across the fleet, worst first."""
    items = [
        i
        for a in store.aircraft()
        for i in due_view(store, a, config, as_of)[2].items
        if i.state != "ok"
    ]
    return sorted(items, key=lambda i: _rank(i.state, i.remaining, i.limit))


def fleet_due_cued(
    store: Store, config: FleetConfig, as_of: datetime | None = None
) -> list[DueItemCueOut]:
    items = [
        i
        for a in store.aircraft()
        for i in due_cued(*due_view(store, a, config, as_of)).items
        if i.state != "ok"
    ]
    return sorted(items, key=lambda i: _rank(i.state, i.remaining, i.limit))


def showcase_keys() -> set[str]:
    """The public showcase aircraft: real flights, no maintenance record held or accepted."""
    from uas_workbench.fleet.showcase import ALFA_KEY, PX4_KEY  # avoids an import cycle

    return {ALFA_KEY, PX4_KEY}


def grounded_view(
    store: Store,
    aircraft: Aircraft,
    config: FleetConfig,
    as_of: datetime | None = None,
    cues: bool = False,
) -> tuple[GroundedFlights, GroundedFlightsOut]:
    """The logged flights of one aircraft that started while the records show it grounded,
    among the logs that had ended by `as_of` (default: now), and the logs not judged with
    why. Each log is judged on the board at its own start, as the ledger stands today."""
    at = as_of or clock.now()
    excluded = (
        f"aircraft {aircraft.key} is a public showcase aircraft: no maintenance record is held "
        "or accepted for it, so its flights are not judged"
        if aircraft.key in showcase_keys()
        else None
    )
    result = grounded_flights(
        aircraft.key,
        store.flights(aircraft.key),
        lambda t: due_view(store, aircraft, config, t)[:2],
        until=at,
        tolerance_s=config.tolerance_s,
        excluded=excluded,
    )
    out = GroundedFlightsOut(
        aircraft_key=aircraft.key,
        synthetic=aircraft.synthetic,
        as_of=in_utc(at),
        logs=result.logs,
        judged=result.judged,
        findings=[_grounded_out(f, aircraft.synthetic, cues) for f in result.findings],
        not_judged=[
            NotJudgedOut(log_ref=n.log_ref, utc_start=_maybe(n.utc_start), why=n.why)
            for n in result.not_judged
        ],
    )
    return result, out


def _grounded_out(
    f: GroundedFlight, synthetic: bool, cues: bool
) -> GroundedFlightCueOut | GroundedFlightOut:
    plain = GroundedFlightOut(
        aircraft_key=f.aircraft_key,
        kind=GROUNDED_KIND,
        log_ref=f.log_ref,
        utc_start=f.utc_start,
        status=f.status,
        status_reasons=list(f.reasons),
        message=f.message,
        synthetic=synthetic,
    )
    if not cues:
        return plain
    return GroundedFlightCueOut(**plain.model_dump(), cue=f.cue, cause_cues=list(f.cause_cues))


def fleet_grounded(
    store: Store, config: FleetConfig, as_of: datetime | None = None, cues: bool = False
) -> FleetGroundedOut:
    """Every such flight across the fleet, in the order the logs started."""
    at = as_of or clock.now()
    views = [grounded_view(store, a, config, at, cues)[1] for a in store.aircraft()]
    findings = sorted(
        (f for v in views for f in v.findings), key=lambda f: (f.utc_start, f.aircraft_key)
    )
    return FleetGroundedOut(
        as_of=in_utc(at),
        logs=sum(v.logs for v in views),
        judged=sum(v.judged for v in views),
        not_judged=sum(len(v.not_judged) for v in views),
        findings=findings,
    )


NOT_KNOWN = float("nan")  # a gauge that cannot be computed, never 0
LATEST_OFFSET = "+14:00"  # the offset clock.latest writes the present at, as a label shows it
# The date the gauges' calendar items were last counted to (issue #179); None before the
# first refresh. Set with the gauges, under `_REFRESHING`.
_counted: date | None = None
# Held by one refresh of the gauges at a time, from before it reads the store until its last
# gauge is set, so the refreshes set the gauges in the order they read the store.
_REFRESHING = threading.Lock()


def refresh_gauges(store: Store, config: FleetConfig) -> None:
    """Recompute every gauge from the store. A record the store cannot read (issue #43) is
    named in the log, once per record; the aircraft whose state it leaves unknown count as
    unknown, and a count no aircraft can be left out of (findings by kind, due items by
    state) is NaN rather than a number computed without the record.

    Every aircraft is computed at one time and in one snapshot, so the whole ledger is read
    once and folded at that time once for the fleet (issue #92): each due list was its own
    read at its own "now", which read and folded the ledger twice per aircraft after every
    write. The snapshot takes no write lock. One refresh runs at a time (`_REFRESHING`): two
    writes answered at once each refresh after their commit, and the one that read the store
    first set its gauges last, so the older state's stood.

    A scraper sends no `as_of`, so the calendar items are counted to the latest local date
    anywhere (clock.latest, issue #179): late for no reader, whatever zone this machine is in.
    `uasw_calendar_counted_to` names that date, and `gauges_counted_to` gives it, so that a
    scrape can compute the gauges again once the date has changed."""
    global _counted
    with _REFRESHING, store.snapshot():
        at = clock.latest()
        FLIGHTS_STORED.set(store.flight_count())
        kinds: Counter[str] = Counter()
        statuses: Counter[str] = Counter()
        states: Counter[str] = Counter()
        problems: dict[str, UnreadableRecord] = {}
        findings_known = due_known = True
        for aircraft in store.aircraft():
            try:
                result, _ = reconcile_view(store, aircraft, config)
                kinds.update(f.kind for f in result.findings)
            except UnreadableRecord as exc:
                problems[exc.detail] = exc
                findings_known = False
            try:
                due, state, _ = due_view(store, aircraft, config, at)
                statuses[state.status if is_known(state.status) else "unknown"] += 1
                states.update(i.state for i in due.items)
            except UnreadableRecord as exc:
                problems[exc.detail] = exc
                statuses["unknown"] += 1
                due_known = False
        for kind in ("unlogged_flight", "counter_mismatch"):
            FINDINGS.labels(kind=kind).set(kinds.get(kind, 0) if findings_known else NOT_KNOWN)
        for status in (*config.states, "unknown"):
            AIRCRAFT_BY_STATUS.labels(status=status).set(statuses.get(status, 0))
        for state_name in DUE_ORDER:
            count = states.get(state_name, 0) if due_known else NOT_KNOWN
            DUE_ITEMS.labels(state=state_name).set(count)
        day = counted_to(at)
        CALENDAR_COUNTED_TO.labels(date=day.isoformat(), utc_offset=LATEST_OFFSET).set(1)
        if _counted is not None and _counted != day:  # one sample: the date before it goes
            CALENDAR_COUNTED_TO.remove(_counted.isoformat(), LATEST_OFFSET)
        _counted = day
    for problem in problems.values():
        logger.warning(
            "stored record cannot be read",
            extra={
                "table": problem.table,
                "row_id": problem.row_id,
                "subject": problem.subject,
                "detail": problem.detail,
            },
        )


def gauges_counted_to() -> date | None:
    """The date the gauges' calendar items were last counted to; None before any refresh."""
    return _counted


# The header of an answer whose calendar items were counted to a date its reader did not send.
COUNTED_TO = "UASW-Counted-To"


class Headers(Protocol):
    """Where a header is set: a response's headers, or a dict for a response built later."""

    def __setitem__(self, key: str, value: str) -> None: ...


def counted_to_header(at: datetime) -> str:
    """What an answer computed at `at`, the present written at the latest local date anywhere
    (clock.latest), says in its UASW-Counted-To header (issue #179): the date, the offset it
    is the date at, the instant, why, what it costs and how to count to a date of one's own."""
    return (
        f"calendar items are counted to {counted_to(at)}, the date at UTC+14:00 (the latest "
        f"local date anywhere) at {in_utc(at):%Y-%m-%dT%H:%M:%SZ}, because no as_of was sent; "
        "no reader's own date is later, and a reading can be up to two days early. Send as_of "
        "with your UTC offset to count to the later of your date as given and its UTC date."
    )


# ---- the application -------------------------------------------------------------------

READERS = {".ulg": read_ulog, ".bin": read_dataflash}


AsOf = Annotated[
    datetime | None,
    Query(
        description="Compute at this time instead of now. A time with an offset keeps it and "
        "one with none is UTC; a calendar item counts to the later of its date as given and its "
        "UTC date. Left out, now, counted to the date at UTC+14:00, the latest local date "
        "anywhere, so that no reader's own date is later (issue #179): a reading can be up to "
        "two days early, and the answer's UASW-Counted-To header names the date. Send your own "
        "offset to count to the later of your date as given and its UTC date."
    ),
]
# The same parameter on the routes that count no calendar item to a time nobody sent: the
# grounded-flights routes and the records summaries. A read of one with no `as_of` takes this
# machine's present, as on 0.6.8, and its answer carries no UASW-Counted-To header, so their
# description is the one 0.6.8 gave, word for word, and does not promise either.
AsOfCut = Annotated[
    datetime | None,
    Query(
        description="Compute at this time instead of now. A time with an offset keeps it and "
        "one with none is UTC; a calendar item counts to the later of its date as given and its "
        "UTC date. Left out, now with this server machine's UTC offset (issue #176): a client in "
        "another zone sends its own offset."
    ),
]
Cues = Annotated[
    bool,
    Query(
        description="Add a short cue (at most 40 characters, from the same data) beside every "
        "sentence: `cue` on each due item, `status_cue` and `status_cues` on the board state. "
        "Without it the response is exactly as before."
    ),
]


def _utc(value: datetime | None) -> datetime | None:
    """A time as it came in: one with an offset keeps it, so that its date as given is known
    (issue #174); a naive one is taken as UTC, so the engine always compares aware datetimes.
    Every answer shows it in UTC."""
    if value is None:
        return value
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _remove(path: Path) -> None:
    """Delete the temporary upload; on Windows a just-released handle can need a retry."""
    for attempt in range(5):
        try:
            os.unlink(path)
            return
        except PermissionError:
            gc.collect()
            time.sleep(0.05 * (attempt + 1))
    logger.warning("temporary upload not removed", extra={"path": str(path)})


# The upload is copied to its temporary file this much at a time, never whole (issue #89).
COPY_PIECE = 1 << 20


def _copied(log: UploadFile, suffix: str) -> Path:
    """The upload in a temporary file of its own, copied a piece at a time. A copy that fails
    (the disk is full, the folder cannot be written) removes what it wrote and answers 503."""
    path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            path = Path(tmp.name)
            shutil.copyfileobj(log.file, tmp, COPY_PIECE)
    except BaseException as exc:
        if path is not None:
            _remove(path)
        if isinstance(exc, OSError):
            detail = f"the upload could not be copied to a temporary file: {exc.strerror or exc}"
            raise HTTPException(503, detail) from exc
        raise
    return path


# The writes whose body FastAPI reads before their write check runs: a JSON body whole into
# memory, a form's file part spooled to disk. UploadGuard runs the check first; a test holds
# every route behind the write check that takes a body to this set.
WRITE_BODIES = frozenset({"/entries", "/ingest"})


class UploadGuard:
    """A write's body, checked as it arrives (issue #89). FastAPI reads a request body to the
    end (a JSON body into memory, a form's file part spooled to disk) before the route's
    dependencies run, so the write check, and any size check in the route, came after every
    byte was received, even from a client without the token. Here, before the first byte of
    the body is read: the write check; for POST /ingest, then the declared length against the
    limit, and the bytes are counted as they are read, so a body with no declared length is
    refused once it passes the limit (one longer than it declares is cut at its declared
    length by the HTTP server, which a test holds). A refusal is raised into the form parser,
    which closes the parts it spooled."""

    def __init__(
        self, app: ASGIApp, check: Callable[[Request], None], cap: int, detail: str
    ) -> None:
        self.app = app
        self.check = check
        self.cap = cap
        self.detail = detail

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or scope["path"] not in WRITE_BODIES
        ):
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        capped = scope["path"] == "/ingest"
        started = False
        seen = 0

        async def counted() -> Message:
            nonlocal started, seen
            if not started:
                started = True
                self.check(request)
                declared = request.headers.get("content-length", "")
                if capped and declared.isdigit() and int(declared) > self.cap:
                    raise HTTPException(413, self.detail)
            message = await receive()
            if capped and message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > self.cap:
                    raise HTTPException(413, self.detail)
            return message

        await self.app(scope, counted, send)


LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def create_app(
    store: Store,
    config: FleetConfig | None = None,
    write_token: str | None = None,
    log_limit_mib: int | None = None,
) -> FastAPI:
    """`write_token`: the bearer token writes must carry; None reads UASW_WRITE_TOKEN from the
    environment; with neither set, writes are accepted from loopback addresses only.
    `log_limit_mib`: the size limit on one log; None reads UASW_MAX_LOG_MIB (a ValueError when
    it is not a whole number above 0), else 512 MiB (service/limits.py)."""
    cfg = config or load_config()
    token = write_token if write_token is not None else os.environ.get("UASW_WRITE_TOKEN") or None
    limit_mib = log_limit_mib if log_limit_mib is not None else max_log_mib()
    limit = limit_mib << 20
    over_limit = too_large(limit_mib)
    app = FastAPI(
        title="UAS Sustainment Workbench",
        version=__version__,
        description=DESCRIPTION,
        license_info={"name": "Apache-2.0"},
    )
    refresh_gauges(store, cfg)
    store.readable()  # read the whole store once now, so /health never does on a call
    store.journal_state()  # walk the journal once now, so the records summary never does on a call

    async def unreadable(request: Request, exc: Exception) -> JSONResponse:
        """A read that depends on a stored record the store cannot read: 503 with the record
        named, never a bare 500. The store is unavailable for that read until it is repaired."""
        assert isinstance(exc, UnreadableRecord)
        return JSONResponse(status_code=503, content={"detail": exc.detail})

    app.add_exception_handler(UnreadableRecord, unreadable)

    async def busy(request: Request, exc: Exception) -> JSONResponse:
        """A write that waited the busy timeout for another connection's write lock (a
        `uasw` command, another service on the file): 503 with the sentence, nothing written,
        never a 500 (issue #69)."""
        assert isinstance(exc, StoreBusy)
        return JSONResponse(status_code=exc.status, content={"detail": exc.detail})

    app.add_exception_handler(StoreBusy, busy)

    async def damaged(request: Request, exc: Exception) -> JSONResponse:
        """The store file changed outside the service and fails SQLite's integrity check, or was
        replaced or removed, while the service ran (part of issue #73): 503 naming it, on
        every route that reads or writes the store, /health included, nothing written."""
        assert isinstance(exc, StoreDamaged)
        return JSONResponse(status_code=exc.status, content={"detail": exc.detail})

    app.add_exception_handler(StoreDamaged, damaged)

    async def unusable(request: Request, exc: Exception) -> JSONResponse:
        """Anything else SQLite refuses on the store file (it cannot be opened, written or
        read): 503 with SQLite's sentence, never a 500; a write is rolled back with it."""
        detail = f"the store cannot be read or written: {exc}"
        logger.warning("store refused", extra={"detail": detail})
        return JSONResponse(status_code=503, content={"detail": detail})

    app.add_exception_handler(sqlite3.DatabaseError, unusable)

    def writer(request: Request) -> None:
        """Every write goes through here, POST /entries and POST /ingest, and so does
        GET /journal/verify, which reads every row of the store on a call."""
        if token:
            if request.headers.get("authorization") != f"Bearer {token}":
                raise HTTPException(
                    401, "writes need the token set in UASW_WRITE_TOKEN as a bearer token"
                )
            return
        host = request.client.host if request.client else ""
        if host not in LOOPBACK:
            raise HTTPException(
                403,
                f"writes are accepted from this machine only and this request came from {host}; "
                "set UASW_WRITE_TOKEN on the service to allow writes with a token",
            )

    # Inside `observe` (middleware added later runs first), so its refusals are logged too.
    app.add_middleware(UploadGuard, check=writer, cap=limit + FORM_ALLOWANCE, detail=over_limit)

    @app.middleware("http")
    async def observe(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - started
        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)
        HTTP_REQUESTS.labels(request.method, path, str(response.status_code)).inc()
        HTTP_LATENCY.labels(request.method, path).observe(duration)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": path,
                "status": response.status_code,
                "duration_ms": round(duration * 1000, 2),
            },
        )
        return response

    def _at(as_of: datetime | None, headers: Headers) -> datetime:
        """The time a read that counts calendar items is computed at: `as_of` as it was sent,
        and the answer is as before; with none sent, the present written at the latest local
        date anywhere (clock.latest, issue #179), and the answer's header says so."""
        sent = _utc(as_of)
        if sent is not None:
            return sent
        at = clock.latest()
        headers[COUNTED_TO] = counted_to_header(at)
        return at

    def _aircraft_or_404(key: str) -> Aircraft:
        aircraft = store.get_aircraft(key)
        if aircraft is None:
            raise HTTPException(status_code=404, detail=f"aircraft {key!r} is not in the store")
        return aircraft

    @app.get("/health", tags=["service"])
    def health() -> dict[str, object]:
        # `ok` when every stored record reads; `degraded`, with the first record that cannot
        # be read named under `unreadable`, when one does not. Answered from what the store
        # knows: it reads every record at startup and again only after another connection
        # has changed the file, never because /health was called again (the container checks
        # it every 10 s with a 3 s timeout, and it needs no token). A comment, not a
        # docstring: the OpenAPI document stays as it was.
        problem = store.readable()
        body: dict[str, object] = {
            "status": "ok" if problem is None else "degraded",
            "version": __version__,
            "aircraft": len(store.aircraft()),
            "flights": store.flight_count(),
        }
        if problem is not None:
            body["unreadable"] = problem.detail
        return body

    @app.get("/aircraft", tags=["fleet"], response_model=list[AircraftCueOut | AircraftOut])
    def list_aircraft(
        response: Response, as_of: AsOf = None, cues: Cues = False
    ) -> list[AircraftOut]:
        """The board: every aircraft with its state and reasons, now or at `as_of`."""
        view = aircraft_cued if cues else aircraft_view
        at = _at(as_of, response.headers)
        return [view(store, a, cfg, _utc(as_of), at) for a in store.aircraft()]

    @app.get("/aircraft/{key}", tags=["fleet"], response_model=AircraftCueOut | AircraftOut)
    def get_aircraft(
        key: str, response: Response, as_of: AsOf = None, cues: Cues = False
    ) -> AircraftOut:
        view = aircraft_cued if cues else aircraft_view
        aircraft = _aircraft_or_404(key)
        return view(store, aircraft, cfg, _utc(as_of), _at(as_of, response.headers))

    @app.get("/aircraft/{key}/flights", tags=["flights"], response_model=list[FlightOut])
    def list_flights(key: str) -> list[FlightOut]:
        _aircraft_or_404(key)
        return [flight_view(r) for r in store.flights(key)]

    @app.get("/aircraft/{key}/reconcile", tags=["reconcile"], response_model=ReconcileOut)
    def reconcile_aircraft(key: str) -> ReconcileOut:
        return reconcile_view(store, _aircraft_or_404(key), cfg)[1]

    @app.get("/fleet/findings", tags=["reconcile"], response_model=list[FindingOut])
    def fleet_findings() -> list[FindingOut]:
        return [f for a in store.aircraft() for f in reconcile_view(store, a, cfg)[1].findings]

    @app.get("/aircraft/{key}/due", tags=["life"], response_model=DueCueOut | DueOut)
    def aircraft_due(
        key: str, response: Response, as_of: AsOf = None, cues: Cues = False
    ) -> DueOut:
        """Component life and inspection due list, and the board state with its reasons."""
        aircraft = _aircraft_or_404(key)
        due, state, out = due_view(store, aircraft, cfg, _at(as_of, response.headers))
        return due_cued(due, state, out) if cues else out

    @app.get("/fleet/due", tags=["life"], response_model=list[DueItemCueOut | DueItemOut])
    def fleet_due_items(
        response: Response, as_of: AsOf = None, cues: Cues = False
    ) -> Sequence[DueItemOut]:
        """What a maintenance lead asks first: everything due soon or overdue, worst first."""
        at = _at(as_of, response.headers)
        return fleet_due_cued(store, cfg, at) if cues else fleet_due(store, cfg, at)

    @app.get("/aircraft/{key}/grounded-flights", tags=["life"], response_model=GroundedFlightsOut)
    def aircraft_grounded_flights(
        key: str, as_of: AsOfCut = None, cues: Cues = False
    ) -> GroundedFlightsOut:
        """Logged flights that started while the records show the aircraft unserviceable, in
        maintenance or AOG, each judged on the board at its own log's start; and the logs not
        judged, with why. A report of what the records show: no log is refused, and a state
        that is not known is never a finding."""
        return grounded_view(store, _aircraft_or_404(key), cfg, _utc(as_of), cues)[1]

    @app.get("/fleet/grounded-flights", tags=["life"], response_model=FleetGroundedOut)
    def fleet_grounded_flights(as_of: AsOfCut = None, cues: Cues = False) -> FleetGroundedOut:
        """Every such flight across the fleet, in the order the logs started."""
        return fleet_grounded(store, cfg, _utc(as_of), cues)

    def _pack(key: str, as_of: datetime | None, headers: Headers) -> dict[str, Any]:
        from uas_workbench.evidence import build_pack  # the pack builds on this module's views

        aircraft = _aircraft_or_404(key)
        return build_pack(
            store,
            aircraft.key,
            cfg,
            as_of=_at(as_of, headers),
            commit=os.environ.get("UASW_COMMIT") or None,
        )

    @app.get("/aircraft/{key}/evidence", tags=["evidence"])
    def evidence_json(key: str, response: Response, as_of: AsOf = None) -> dict[str, Any]:
        """Draft evidence pack for OSO #03 as data: it shows no compliance, claims no
        robustness level and certifies nothing; every value comes from the records."""
        return _pack(key, as_of, response.headers)

    @app.get("/aircraft/{key}/evidence.html", tags=["evidence"], response_class=HTMLResponse)
    def evidence_html(key: str, as_of: AsOf = None) -> HTMLResponse:
        """The same pack as one self-contained HTML document, printable to PDF."""
        from uas_workbench.evidence import render_html

        headers: dict[str, str] = {}  # the header of a read with no as_of, when it has one
        return HTMLResponse(render_html(_pack(key, as_of, headers)), headers=headers)

    def _records(key: str, as_of: datetime | None) -> dict[str, Any]:
        from uas_workbench.evidence import build_records

        aircraft = _aircraft_or_404(key)
        return build_records(
            store,
            aircraft.key,
            cfg,
            as_of=_utc(as_of) or clock.now(),
            commit=os.environ.get("UASW_COMMIT") or None,
        )

    @app.get("/aircraft/{key}/records", tags=["evidence"])
    def records_json(key: str, as_of: AsOfCut = None) -> dict[str, Any]:
        """Draft records summary for the operator's own review, as data: what the workbench
        holds against the record-keeping points of UAS.SPEC.050(1)(g) of Regulation (EU)
        2019/947, with the write journal's head and verify result. It states no record as
        true, decides nothing and certifies nothing. The verify result is the one the store
        already holds (walked at startup, moved on by the store's own writes, walked again
        only after another connection changed the file), so this needs no token."""
        return _records(key, as_of)

    @app.get("/aircraft/{key}/records.html", tags=["evidence"], response_class=HTMLResponse)
    def records_html(key: str, as_of: AsOfCut = None) -> HTMLResponse:
        """The same summary as one self-contained HTML document, printable to PDF."""
        from uas_workbench.evidence import render_records_html

        return HTMLResponse(render_records_html(_records(key, as_of)))

    def _fleet_records(as_of: datetime | None) -> dict[str, Any]:
        from uas_workbench.evidence import build_fleet_records

        return build_fleet_records(
            store,
            cfg,
            as_of=_utc(as_of) or clock.now(),
            commit=os.environ.get("UASW_COMMIT") or None,
        )

    @app.get("/fleet/records", tags=["evidence"])
    def fleet_records_json(as_of: AsOfCut = None) -> dict[str, Any]:
        """Draft records summary for the operator's own review, for the whole fleet, as data:
        one row per aircraft with the statuses and span its own summary gives, fleet-level
        counts, and one write journal head and verify result for the whole store. Every row
        and the head come from one snapshot of the store, which holds no write lock. It
        states no record as true, decides nothing and certifies nothing, and it needs no
        token: the verify result is the one the store already holds, read once per build,
        never walked per row or per call."""
        return _fleet_records(as_of)

    @app.get("/fleet/records.html", tags=["evidence"], response_class=HTMLResponse)
    def fleet_records_html(as_of: AsOfCut = None) -> HTMLResponse:
        """The same fleet summary as one self-contained HTML document, printable to PDF."""
        from uas_workbench.evidence import render_fleet_records_html

        return HTMLResponse(render_fleet_records_html(_fleet_records(as_of)))

    @app.post(
        "/entries",
        tags=["ledger"],
        status_code=201,
        response_model=EntryOut,
        dependencies=[Depends(writer)],
    )
    def append_entry(body: EntryIn) -> EntryOut:
        """Append one maintenance entry. Entries are never edited; a correction supersedes.

        Refusals: 404 unknown aircraft or component, 403 a public showcase aircraft, 409 a
        transition the records cannot accept, 422 a shape error. Nothing is written then.
        """
        now = clock.now().astimezone(UTC)
        entry = Entry(
            id=None,
            subject=body.subject,
            kind=body.kind,
            occurred_utc=_utc(body.occurred_utc) or body.occurred_utc,
            recorded_utc=now.replace(microsecond=0),
            entered_by=body.entered_by,
            statement=body.statement,
            details=body.details,
            supersedes=body.supersedes,
            reason=body.reason,
            synthetic=False,
        )
        try:
            stored = append(store, entry, policy=cfg.life, now=now, tolerance_s=cfg.tolerance_s)
        except LedgerError as exc:
            raise HTTPException(exc.status, exc.detail) from exc
        refresh_gauges(store, cfg)
        logger.info(
            "entry",
            extra={"entry_id": stored.id, "kind": stored.kind, "subject": stored.subject},
        )
        return entry_view(store, stored)

    @app.get("/entries", tags=["ledger"], response_model=list[EntryOut])
    def list_entries(
        subject: str | None = None,
        aircraft: str | None = None,
        include_superseded: bool = False,
    ) -> list[EntryOut]:
        """The ledger, in the order entered. `subject` filters by exact subject; `aircraft`
        gives an aircraft's history, component moves included. Superseded entries are left
        out unless asked."""
        dead = store.projection().superseded_by
        found = entries_about(store, aircraft) if aircraft else store.entries(subject)
        return [entry_view(store, e) for e in found if include_superseded or e.id not in dead]

    @app.get("/entries/{entry_id}", tags=["ledger"], response_model=EntryOut)
    def get_entry(entry_id: int) -> EntryOut:
        entry = store.entry(entry_id)
        if entry is None:
            raise HTTPException(404, f"entry {entry_id} does not exist")
        return entry_view(store, entry)

    @app.get("/components", tags=["ledger"], response_model=list[ComponentOut])
    def list_components() -> list[ComponentOut]:
        return [component_view(store, c) for c in store.components()]

    @app.get("/components/{component_id}", tags=["ledger"], response_model=ComponentOut)
    def get_component(component_id: str) -> ComponentOut:
        found = [c for c in store.components() if c.id == component_id]
        if not found:
            raise HTTPException(404, f"component {component_id!r} is not registered")
        return component_view(store, found[0], with_entries=True)

    @app.post(
        "/ingest",
        tags=["flights"],
        status_code=201,
        response_model=FlightOut,
        dependencies=[Depends(writer)],
    )
    def ingest(
        aircraft_key: Annotated[str, Form()],
        log: Annotated[UploadFile, File()],
        licence: Annotated[str, Form()] = "unknown",
        attribution: Annotated[str, Form()] = "unknown",
    ) -> FlightOut:
        """Parse one log into a flight record. The raw log is read once and not kept."""
        if log.size is not None and log.size > limit:
            # Over the limit, within the allowance UploadGuard reads for the form's fields.
            raise HTTPException(413, over_limit)
        suffix = Path(log.filename or "").suffix.lower()
        reader = READERS.get(suffix)
        if reader is None:
            raise HTTPException(422, f"unsupported file type {suffix!r}; expected .ulg or .bin")
        path = _copied(log, suffix)
        record: FlightRecord | None = None
        error = ""
        try:
            record = reader(path, licence=licence, attribution=attribution)
        except Exception as exc:
            error = str(exc)
        finally:
            # The failed parser's file handle lives in the exception's traceback; it is
            # released once the except block ends, so the temp file is removed only now.
            _remove(path)
        if record is None:
            raise HTTPException(422, f"not a readable PX4 ULog or ArduPilot DataFlash log: {error}")
        record = dataclasses.replace(record, log_ref=Path(log.filename or "upload").stem)
        try:
            # The aircraft's row, when it is new, and the flight: one transaction (issue #69).
            store.add_log(aircraft_key, record)
        except DuplicateFlight as exc:
            raise HTTPException(409, str(exc)) from exc
        refresh_gauges(store, cfg)
        logger.info("ingested", extra={"aircraft_key": aircraft_key, "log_ref": record.log_ref})
        return flight_view(record)

    @app.get(
        "/journal/verify",
        tags=["ledger"],
        response_model=JournalVerifyOut,
        dependencies=[Depends(writer)],
    )
    def verify_journal(
        head: Annotated[
            str | None,
            Query(
                pattern=r"^[0-9a-f]{64}$",
                description="A head reported earlier. The answer says whether the records are "
                "unchanged since it: a chain truncated or recomputed below it fails here and "
                "nowhere else.",
            ),
        ] = None,
    ) -> JournalVerifyOut:
        """Verify the write journal: every entry and flight record against the hash chain
        written with it. Reports the head, the length and, on a break, the first bad link and
        what kind of break it is. Unchanged since a head is all it says; it does not say that
        the records are correct.

        Guarded like a write, though it writes nothing: it reads every row of the store on a
        call, which is the costliest read the service has (LIMITS.md gives the measured cost),
        and only who may write may ask for it. The walk is a snapshot on the request thread's own
        reading connection, so a write made meanwhile lands at once and is in the next walk."""
        # The file whole first, as `uasw verify` checks it before its walk: the walk reads only
        # the journaled rows, and a file failing SQLite's integrity check is refused (503) from
        # then on (issue #107). A comment, not the docstring: the OpenAPI document stays as it was.
        store.check_whole()
        result = store.verify_journal(head)
        return JournalVerifyOut(
            ok=result.ok,
            head=result.head,
            length=result.length,
            broken=JournalBreakOut(**dataclasses.asdict(result.broken)) if result.broken else None,
            given=result.given,
            given_at=result.given_at,
            migration=(
                JournalMigrationOut(**dataclasses.asdict(result.migration))
                if result.migration
                else None
            ),
            line=result.line,
        )

    @app.get("/metrics", tags=["service"], response_class=PlainTextResponse)
    def metrics() -> Response:
        # The gauges are computed after a write, and again here once the date their calendar
        # items are counted to has changed (issue #179): an item that falls due while the
        # service runs was not in them until the next write. One fold of the store a day,
        # and one more for every scrape that arrives while it runs (one at a time); a
        # store that cannot be read then answers 503, as on every route that reads it. A
        # comment, not a docstring: the OpenAPI document stays as it was.
        if counted_to(clock.latest()) != gauges_counted_to():
            refresh_gauges(store, cfg)
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app
