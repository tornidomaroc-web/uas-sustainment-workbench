# Changelog

## Unreleased

What operators see change:

- A service read that sends no `as_of`, and the `/metrics` gauges, count calendar items to
  the date at UTC+14:00, the latest local date anywhere, so that no reader's own date is
  later than the date counted to, whatever zone the service and the reader are in (#179).
  0.6.8 counted them to the later of the date of the machine the service runs on and its
  UTC date, one day late for a client whose own date was already the next day. The answer's
  `UASW-Counted-To` header and the `uasw_calendar_counted_to` series name the date; the
  item's sentence names it from 10:00 UTC to midnight UTC, when it is later than the UTC
  date, and not in the other ten hours. A read that sends `as_of` is answered as on 0.6.8,
  and so is every `uasw` command.

Earlier than on 0.6.8, never later:

- #179: with no `as_of`, `/aircraft`, `/aircraft/{key}`, `/aircraft/{key}/due`, `/fleet/due`,
  `/aircraft/{key}/evidence` and `/aircraft/{key}/evidence.html` took the present of the
  machine the service runs on, and so did the gauges `uasw_aircraft_by_status` and
  `uasw_due_items`. They now take the same instant written at UTC+14:00, and the #174 bound
  counts to its date. Measured, the service its own process on a machine in UTC, the clock
  fixed at 21:00 UTC on 2026-08-31, where a client at +05:00 has 02:00 on 1 September: an
  annual inspection and a battery pack's calendar life due by 2026-08-31 read due in 0 days,
  serviceable; they now read 1 day overdue, unserviceable, on the six routes and in the
  gauges, as they do with `as_of=2026-09-01T02:00:00+05:00`. The due-soon threshold moves
  the same way. On a machine at -05:00, +05:00 or +14:00 the reading is the same as on the
  machine in UTC: the service's own zone no longer enters it.
- The cost: the date at UTC+14:00 changes at 10:00 UTC, so a reading with no `as_of` is one
  day earlier than the reader's own date gives from 10:00 UTC until the reader's own
  midnight. For a reader in UTC that is 14 hours of every day; for a reader at -10:00 or
  west of it, every hour; and for one hour a day at -11:00, two at -12:00, it is two days
  earlier. Measured as above at 10:00 UTC on 2026-08-31, the items due by 2026-08-31 read 1
  day overdue, unserviceable, where 0.6.8 on a machine in UTC read due in 0 days,
  serviceable, and where every reader west of +14:00 still has 31 August. A reader who
  sends `as_of` with their own offset is counted to the later of their date as given and
  its UTC date, as on 0.6.8; `uasw ask` sends it.
- The gauges were computed when the service started and after each write, never because
  time passed: an item that fell due while the service ran was not in them until the next
  write, on every machine. A scrape now computes them again once the date they are counted
  to has changed, which reads the store once a day, and once more for every scrape that
  arrives while that read is running (16 scrapes released together at one date change
  computed 16 times, one at a time); if the store file cannot be read then, that scrape is
  answered 503 with the reason and no series at all, as every route that reads the store
  is, and the scrape after the file is restored in place is answered with the new date's
  values.
- Not changed: an answer to a read that sends `as_of`; the records summaries and the
  grounded-flights routes, which count no calendar item to a date nobody sent, send no
  `UASW-Counted-To` header and keep the `as_of` description 0.6.8 gave in `/openapi.json`;
  `uasw export-static`, whose page states the time it was computed at, and every other
  `uasw` command, which count to their own machine's date (#176). No row is rewritten, and
  `uasw verify` prints the same journal head as before.

## 0.6.8 (2026-12-24)

What operators see, late readings before anything else (figures in the entries below):

- Still late, a service read that sends no `as_of`: it counts to the date of the machine the
  service runs on, so a client whose own date is already the next day reads a calendar item
  one day late. Send `as_of` with your offset (#179).
- Late since 0.6.7, which did not say so: around a leap day the records summary can say the
  records reach back 3 years some hours before a count on local dates allows. Do not rely on
  "covered" read on 28 or 29 February, local date: read it again on 1 March, where "covered"
  was not late in any case run and "not yet 3 years" can still be early for part of the day
  (#180).
- Still late, a log whose file name is already stored for its aircraft: it is not stored,
  even when it is another flight, so that flight is missing from the counts. Give each log a
  name of its own (#147).
- Still late, a row written with no `--at` by 0.6.7 or earlier: it holds the UTC time alone.
  LIMITS.md gives the repair, a correction giving the same instant with its offset.
- Fixed (#176): with no `--at` or `--as-of`, 0.6.7 took the time now in UTC and lost the
  machine's local date, so a calendar item (an annual inspection, a part's calendar life)
  could read one day late, or a month late for an annual inspection recorded on a month's
  last evening west of UTC. A time left out now carries the machine's own UTC offset, so the
  item counts from the earlier, and to the later, of the machine's local date and the UTC
  date. It reads no later than on 0.6.7, and can read earlier.
- On a machine whose zone is UTC, a container as built included, readings are as on 0.6.7.
  `uasw verify` prints the same journal head as before.

Known issues that can read late: #179, #180, #147, #169, #165, #153 and #87, listed at the
end of this section.

Earlier than on 0.6.7, never later:

- #176: with no `--at`, `uasw record` stamped an entry with the time now in UTC, and with no
  `--as-of`, `evidence`, `records`, `fleet-records` and `ask` counted to it, as the service
  did for a read with no `as_of` and `export-static` did for the page. The clock is now read
  in one place, `uas_workbench.clock`, and a time left out carries the machine's offset, so
  its date as given is that machine's local date and the #174 bound takes it. Measured, each
  command its own process, the clock fixed: an annual inspection recorded with no `--at` at
  22:00 on 2025-08-31 on a -05:00 machine read due by 2026-09-30, in 15 days, serviceable, on
  2026-09-15; it now reads 15 days overdue, unserviceable, as it does given `--at` with its
  offset. An annual due by 2026-08-31, read with no `--as-of` at 02:00 on 2026-09-01 on a
  +05:00 machine, read due in 0 days, serviceable; it now reads 1 day overdue, unserviceable.
  The same holds for a battery pack's calendar life, for an install checked against it
  (refused at 02:30 on the day after the life's last day on a +05:00 machine, where it was
  fitted) and for the due-soon threshold. The mirrors, recording early on the 1st east of UTC
  and reading late on a month's last day west of UTC, read as before: there the UTC date was
  already the bound.
- The cost: where the machine's local date and its UTC date differ, a calendar item reads up
  to one day earlier than 0.6.7 read it, and an inspection recorded late on a month's last
  day west of UTC falls due a month earlier, as #174 states for a time given with its
  offset. New rows keep the machine's offset; times are shown in UTC. The service and its
  `/metrics` gauges count to the present of the machine the service runs on, not the
  client's (#179); a container as built sets no zone and reads as before.

A line of the 0.6.7 section that did not hold. Under "Earlier than on 0.6.6, never later" it
says a calendar reading "can only read earlier". That holds for the calendar items of
`fleet.toml`, and not for the span word of the records summary, which counts 3 calendar years:
0.6.7 began to convert the read time to UTC there and did not say so. Run on 0.6.6, on 0.6.7
and on this version, `uasw records` and the row of `uasw fleet-records` alike (#180):

- West of UTC: the earliest record at 2024-02-29T19:00-05:00, read at 2027-02-28T19:30-05:00.
  0.6.6 says "not yet 3 years", as local dates do; 0.6.7 and this version say "covered".
- East of UTC: the earliest record at 2025-03-01T02:00+05:00, read at
  2028-02-29T03:00+05:00. 0.6.6 says "not yet 3 years", as local dates do; 0.6.7 and this
  version say "covered", and "not yet 3 years" again at 06:00 that day.

Tests and CI, no change to the workbench: the time cap of the `check` job is 25 minutes, and
of the `windows` jobs 30. A comment in `tests/test_local_offset_default.py` said the Windows C
runtime falls back to UTC when a daylight saving rule is written out; run on Windows 11, it
does not, and the comment now says what it does (#181, whose test gap stays open).

Known issues, not fixed in this release; each issue gives its figures.

Can read later than the records allow:

- #179 (in 0.6.6 and 0.6.7 too): a service read that sends no `as_of`, and the `/metrics`
  gauges, which take none, count to the date of the machine the service runs on. With the
  service in UTC at 21:00 on 2026-08-31, a client at +05:00, where it is 02:00 on 1
  September, reads an annual inspection due by 2026-08-31 as due in 0 days, serviceable;
  with `as_of=2026-09-01T02:00:00+05:00`, the plus sign sent as `%2B`, it reads 1 day overdue,
  unserviceable. `uasw ask` sends its own machine's present.
- #180 (new in 0.6.7): around a leap day the span word of the records summary, and of each
  row of the fleet records summary, can say "covered" some hours before local dates allow,
  for an earliest record on local 29 February west of UTC, or early on local 1 March east of
  it. The two cases are above. Until it is fixed, do not rely on "covered" read on 28 or 29
  February, local date: read the summary again on 1 March, local date. Run there at -11:00,
  -05:00, +05:00 and +14:00, on `uasw records` and the row of `uasw fleet-records`, "covered"
  was not late, and east of UTC "not yet 3 years" was still early for part of the day
  (LIMITS.md). At any offset the word can also go back from "covered" to "not yet 3 years"
  for part of 29 February in UTC, which is early, and is so on 0.6.6 too.
- #147 (in 0.6.6 and 0.6.7 too): a log whose file name, its extension aside, is already
  stored for that aircraft is not stored, even when it is another flight. `uasw ingest`
  says so in one warning and exits 0 (#73); `POST /ingest` answers 409. That flight adds no
  cycle, and its hours count only as far as a later log's lifetime counter covers them. Two
  logs of 60 h each, both named `flight.bin`: the 100-hour inspection reads due in 40.0 h,
  serviceable; with the second renamed and ingested, 20.0 h overdue, unserviceable. Give
  each log a name of its own.
- #169 (in 0.6.6 too): a log with no UTC start counts toward no part, so a part can read
  younger than it may be by that log's flight.
- #165: a store written before 0.6.7 that holds two live entries where the records allow one
  reads as it did, in some shapes later than the entries stated last. LIMITS.md gives the
  repairs.
- #153: flight no log covers adds no cycle, and counts toward the part fitted
  when the log before it started, so a cycle limit can read lower, and a part fitted between
  the two logs younger, than they may be.
- #87 (in 0.6.6 too): a log refused as damaged stores nothing, so its flight adds no cycle
  and its hours count only as far as a later log's lifetime counter covers them. The refusal
  says so where the reader names the damage; the refusals of #128, below, do not.

Can read earlier, more used than the records allow:

- #172 (new in 0.6.7): the evidence pack's line for a part and an item's cue give the most
  hours a log of unknown flight time allows, without the least; the item's sentence gives
  both.
- #162 and #155 can show an aircraft unserviceable that is not: inspection hours
  filled in automatically do not follow a later change to the time in service before them, and
  a replaced flight controller's restarted counter is read as the old counter's total of flight
  no log covers.
- #154: the evidence pack and the records summary can give the time in service as not known
  beside a computed board, and count duplicate logs in their totals.

Wording, routes, speed and tests:

- #156: an inspection overdue within its tolerance puts the board at serviceable with deferred
  defects; the item itself says overdue.
- #166: after the earliest entry under an old correction of a correction is retracted, that
  chain cannot be superseded again: two refusals name each other. #167: two ledger refusals
  give no route, or a route that is itself refused.
- #170: a component's registration cannot be corrected with `--supersedes` (refused as already
  registered). Retract it and register the part again; a part already fitted has its install
  retracted before and fitted again after.
- #157: the records summary and the evidence pack are slow on a long history, on read routes
  that need no token, and the time grows faster than the number of logs. Run for this release
  on Windows 11 with Python 3.12, for one aircraft whose daily logs carry a lifetime counter,
  each command alone in its own process, and the figures move from run to run: with 200 logs
  each took about 4 s, in one run; with 400 logs, about 19 s each in one run, and 28 and 31 s
  in another that began with the processor at 100 percent; and the records summary with 1095
  logs took 519 s in one run, the processor load read at 2 percent before it and 18 after,
  and 816 s in another, at 16 before and 11 after. 0.6.7 said about 30 s for three years of
  daily logs; do not count on that figure.
- #145: `uasw-census px4-excerpt` prints a refused key raw, so a key holding a newline or a
  control character breaks its one-line refusal; nothing is written.
- #128: some damaged PX4 ULogs are refused with a raw Python reason, or none, and with no
  word that the flight is left out of the counts (#87); nothing from them is stored.
- #117: `serve` and `seed` on a store that holds data run the whole-file check twice before they
  start (measured for this release: two checks and one journal walk before `serve` answers,
  none for the twenty read requests after it), and the service runs it under the write lock
  at every checkpoint it makes.
- #118: a `seed` refused with 409 folds a sound `-wal` into the file and removes it.
- #135: no test checks that the time cap of `tests/capped.py` ends the child's own processes
  under `python -O`. #181: the test that keeps every read of the clock in one place misses a
  read through an alias or `time.clock_gettime`; none is in the code. Test gaps, not a change
  in what the workbench does.

Also open: #148, #98, #97, #96, #81, #80, #78, #73 and #56.

## 0.6.7 (2026-12-05)

What operators see change (each entry below gives it in full, with its figures):

- An entry keeps its time as given, offset included, and times are shown in UTC. A calendar
  interval counts from the earlier of its start's two dates, as given and in UTC, and to the
  later of a reading's or an install's, so it never reads later than its dates allow (#174).
- An aircraft with no annual inspection on record reads not known, where it read serviceable
  (#150); a log of unknown flight time counts its whole span (#152); inspection hours follow
  the time in service, whatever order the records arrive in (#151).
- What an undo brings back is judged as a new entry; a write leaving two live entries where
  one is allowed is refused (#161). A closing store no longer makes a write wait up to 5 s
  (#127). `uasw-census px4-excerpt` refuses a parameter of a type the ULog format does not
  allow (#141, #143). pyulog is held below 1.4.

Earlier than on 0.6.6, never later: a calendar interval now counts from the earlier of its
start's date as given and its UTC date, and to the later of its end's, where 0.6.6 took the
date as given at both ends, so a calendar reading can only read earlier: by one day for a time
given west of UTC late in the day (an install then is refused on a calendar life's last day),
and by a month for an annual inspection entered east of UTC early on the 1st of a month (#149,
#174). A log's span and an inspection's stated hours can also make an item read earlier, as
their entries say.

After upgrading: `uasw verify` prints the same journal head as before. A pack made from a store
holding entries given with an offset carries another ledger hash with no record changed, so
compare journal heads, not pack hashes. A store holding two live entries where one is allowed
reads as before; LIMITS.md gives each repair (#165). Known issues that can read late: #176,
#169, #165, #153 and #87, listed at the end of this section.

- pyulog is held below 1.4 (`pyulog>=1.3.0,<1.4`). pyulog 1.4.0, published on 2026-11-26,
  changes how a ULog is parsed, and the suite has not been run on it, so until moving to it
  is a change of its own, every install reads a log as 1.3.0 reads it.
- The dev extra pins ruff 0.17.6 and mypy 2.4.1, the versions CI passed with for this
  release, so a release of either cannot turn the checks red with no change to the code;
  moving either is a change of its own (closes #171). An install without the dev extra is
  unchanged.
- A log whose flight time is not known now counts its whole span as hours, the most it can
  have flown (closes #152). Such a log (an ArduPilot log with no STAT messages, a ULog with
  no vehicle_land_detected topic) counted one cycle and no hours, so a part could read younger
  than it may be and an hour item that may be due read not due, with nothing said: a
  propeller set at 299.5 h, fitted during a 1 h log of unknown flight time, read "has 0.5 h
  left of its 300 h life limit". It now reads "is 0.5 h past its 300 h life limit, counting 1
  log whose flight time is not known at the most the records allow (1.0 h): at least 299.5 h
  used, at most 300.5 h", the aircraft is unserviceable, and the due list names the log; the
  evidence pack's usage table gains a column for such spans, only when there are any, and its
  line for each part, like an item's cue, gives that most alone, without the least; the
  page's line under an aircraft's status names every part its time in service counts, such
  spans and the hours before the first log among them. The
  time in service and each part fitted when the log started count its span; an inspection's
  interval counts it when it can lie inside the interval, and a log flown before the
  inspection only as far as the inspection's stated hours exceed what the dated logs give at
  its date. A part that may have reached its limit this way is refused at an install, in a
  sentence that says so; fit another part. An inspection's stated hours are accepted up to
  that most, and its derived hours are as before. The cost is an early reading by the ground
  time inside such a log: 15 % of the flight time on the public PX4 logs, 80 % on the ALFA
  ArduPilot logs, the whole span for a bench run that never flew; 1 of the 59 public logs and
  none of the seed flights has an unknown flight time. A log with no UTC start still counts
  toward no part, a late reading this does not fix. A store written before this keeps its
  rows and its journal head and reads the same way as a new store. The seed, its journal
  head, the SYN-04 pack and the static export's data files are unchanged; its index.html
  changes by that one line.
- Undoing a retraction is judged like a new entry (closes #161). Retracting a retraction, or
  correcting it, brings back the entry it had retracted, and such a write was judged only by
  the kind of the entry it superseded, itself a retraction. With 200 h before the first log,
  a 100-hour inspection before it stated at 150 h and 105 h flown since (55.0 h overdue,
  unserviceable), undoing the retraction of a later entry of 100 h was accepted, and 0.6.6
  then read the item due in 45.0 h, serviceable; so did undoing the retraction of the 150 h
  inspection while 100 h stood (105.0 h overdue before). Now whatever a write brings back or
  retracts again, at any depth, is judged as if it were written today: the entry that comes back
  against the records at its date and by every other check a new entry of its kind faces
  (the next item), the bound on an inspection's hours, and every entry after the earliest one
  the write changes. Refused, with 409 and the entry named: undoing a
  retraction or a correction that brings back an entry the records no longer allow; a
  correction of a retraction, of any kind, that does the same; a correction of the hours
  before the first log by an entry of another kind that leaves an inspection past the bound;
  and undoing the retraction of a component install that would put the part on two aircraft
  or that the records no longer allow. Undoing a correction was already refused, but told the
  operator to retract or correct the entry the correction supersedes, which cannot be done;
  that refusal now names the entry of the hours to correct, or says to record the inspection
  again with at most the hours the records allow. A store written before this that already
  holds such an undo keeps its rows and its journal head, its item reads not known with the
  sentence saying the records disagree, or "at least" so many hours overdue when the dated
  logs since put it past its tolerance (0.6.6 read the store above due in 45.0 h,
  serviceable), and undoing the undo is accepted. The seed, its journal head, the SYN-04 pack
  and the static export are unchanged.
- What a write brings back faces every check a new entry of its kind and date faces (#161,
  second round). The first round judged an entry brought back against the records at its
  date and the bound on an inspection's hours, but not against the checks that look at the
  whole ledger, so undoing a retraction could leave two live entries where the records allow
  one, and the fold read both (bd115ac, real processes): two corrections of one install put
  the part on two aircraft at once, its life counting the hours of both; two corrections of
  one close closed two work orders, and the aircraft read serviceable while one was still in
  work; two corrections of one entry of the hours before the first log folded the older last,
  5.0 h overdue within tolerance where the records gave 205.0 h; a second registration of a
  part dated after its install reset it and dropped the install, and the aircraft lost its
  85.0 h past-limit grounding; and a work order id could be opened twice. Now an entry that
  comes back, at any depth and of any kind, retractions included, is refused with 409 when
  another live entry already supersedes the entry it supersedes, stands at its place in the
  records, registers the same part or opens the same work order id; when its subjects are no
  longer what its kind needs; when fleet.toml no longer names its kind or inspection; and, as
  before, when the records at its date or any later entry cannot take it. Each refusal names
  the entry that would come back and the entry that had ended it, and the way through: for a
  pair, the other entry of the pair and that it is to be retracted first; for fleet.toml,
  that it is to name the kind or inspection first.
- A correction of a correction is refused. Superseding a correction undoes it, whatever the
  kind of the entry superseding it, so the entry it had corrected came back beside the new
  one, both at one place in the records, ordered by nothing and neither judged against the
  other (bd115ac and 0.6.6): a part corrected from X-1 to X-2 and then to X-3 stood on X-1
  and X-3, and an entry of the hours before the first log corrected from 200 h to 300 h and
  then to 250 h read 200 h, 105.0 h overdue where the records state 155.0 h (with an annual
  inspection at 100 h). Replacing a correction now takes two writes: retract it, then
  correct the entry it had corrected, as the refusal says. A correction of a correction of a
  work order open that keeps its id was refused before too, by 0.6.6 as well, as an id in use
  ("work order WO-A already exists"); the same two writes replace it.
- A work order opened without an id is refused when its default id, `WO-<entry id>`, is
  already a work order on that aircraft (bd115ac and 0.6.6 accepted it, and the new order
  replaced the one typed by hand: an order left awaiting parts as WO-3 read as entry 3's
  deferred one, the aircraft serviceable with deferred defects instead of AOG). The refusal
  says to give it a work id of its own.
- A store written before this that already holds such a pair keeps its rows and its journal
  head and reads as it read before; LIMITS.md says what each pair reads and which entry to
  retract to repair it. The seed, its journal head, the SYN-04 pack and the static export are
  unchanged.

- An inspection's hours follow the time in service, whatever order the records arrive in
  (closes #151). A new entry of the hours before the first log was checked only against the
  entries after it, so with 200 h entered, a 100-hour inspection derived at 210 h and 95 h
  flown since, a later entry of 0 h was accepted and the item read "due in 205.0 h" where 5.0
  h were left; now that entry is refused naming the inspection, as a correction of the 200 h
  already was, and so is an inspection stating more hours than a later such entry allows.
  Before the first log an inspection was not checked once hours before the first log were on
  record: with 200 h entered on 2025-12-01, a 100-hour inspection on 2026-01-01 stated at 150
  h and 105 h flown since, the item read 55.0 h overdue, unserviceable, and a later entry of
  100 h turned it into "due in 45.0 h", serviceable. Now an inspection there may state at most
  the hours before the first log plus the logs with no UTC start, and an inspection, or an
  entry, correction or retraction of those hours, that would break it is refused in either
  order, naming the entry. And an inspection's derived hours counted a log with no UTC start
  when it was uploaded first, so the same records read 15.0 h left or 5.0 h overdue within
  tolerance by upload order; now derived hours count the logs the records can date by then,
  the undated log falls inside the interval after the inspection in either order (5.0 h
  overdue within tolerance), and the due list notes each log it cannot place before or after
  the inspection. A store written by 0.6.6 or earlier can hold any of these records; its rows
  are never rewritten and its journal verifies with the same head. There a write is refused
  only when it leaves an inspection further past the bound than the records already did, so
  a new entry of 200 h that puts case A back in agreement is accepted. Such an item reads
  what the records still give, with a sentence saying they disagree: from the first log on,
  the hours flown since the inspection, counted from the least time in service at its date
  (case A reads 5.0 h left; with 220 h more flown, 215.0 h overdue, where 0.6.6 read 15.0 h);
  before it, "at least" so many hours overdue when the dated logs since put it past its
  tolerance, and not known otherwise, never "due in 45.0 h". Records that arrive later on the
  early side still leave a derived figure low, so the item reads due earlier, never later:
  LIMITS says by how much. The seeded fleet states its inspections' hours, so the seed, its
  journal head, the SYN-04 pack and the static export are unchanged.

- A calendar item is counted at the bound that is never late, and every entry keeps its
  time as given (closes #174). Counting every date in UTC (the next entry) read late the
  other way: an annual inspection entered at 2025-08-31T22:00-05:00, late on a month's last
  day west of UTC, read "due by 2026-09-30, in 15 days", serviceable, on 2026-09-15, where
  its date as entered gives due by 2026-08-31, 15 days overdue; a battery whose calendar life
  ended on 2026-08-31, asked at 2026-09-01T02:00+05:00, read 0 days left, serviceable; fitting
  it at that time was accepted; and every new entry lost its offset, so its date as entered
  was gone. Now a calendar interval counts from the earlier of its start's date as entered
  and its UTC date, and to the later of the computation date's, or the install's, date as
  given and its UTC date. The annual reads 15 days overdue and the aircraft unserviceable,
  the battery reads past its life and the aircraft unserviceable, and the install is refused
  in a sentence naming its date as entered. Where the bound reads earlier than the UTC count,
  the item's sentence says which date it counted from or to. The cost: an item whose two
  dates differ reads up to one day earlier than in UTC, and an inspection completed west of
  UTC late on a month's last day falls due a month earlier. Every new entry stores its time
  as given, offset included, and is shown in UTC as before; the assistant's tools ask the
  service with the offset given. A store written by 0.6.6 is read at the bound with no row
  rewritten, so it reads as 0.6.6 read it, or earlier. A row an unreleased build wrote
  between #159 and this change holds the UTC time alone and reads in UTC; a correction giving
  the same time with its offset as entered is accepted and repairs the reading (LIMITS). The
  `--at` and `--as-of` help says how a time with an offset is counted. The seed, its journal
  head, the SYN-04 pack and the static export are unchanged.
- An entry or a query given east of UTC early on a month's first day no longer reads a
  calendar item later than its UTC date allows (closes #149). An entry's time and a query's
  `as_of` kept the offset they were given, and the engine and the ledger took dates in it,
  so an annual inspection entered at 2025-09-01T02:00+05:00 (2025-08-31 21:00 UTC) read due
  by 2026-09-30, in 15 days, serviceable, where its UTC date gives 15 days overdue,
  unserviceable; a pack asked at 2026-08-31T23:30-05:00 kept a battery within its calendar
  life a day after it ended in UTC; and the ledger accepted an install after the last UTC day
  of a calendar life. These now read 15 days overdue, past, and refused, the UTC date being
  the bound the previous entry takes for each. A dated answer echoes `as_of` in UTC, and the
  API, `record history` and the reports show every entry's time in UTC. A store written by
  0.6.6 or earlier can hold entries with an offset: they are shown in UTC with the row never
  rewritten, so the journal verifies with the same head; such a store can show an item due
  earlier, or an aircraft unserviceable, where it read otherwise. An evidence pack made from
  such a store hashes those entries as shown, in UTC, so its ledger hash differs from the one
  0.6.6 gave for the same records although no record changed: across this upgrade a
  different ledger hash does not mean the ledger changed, and the journal head, which stays,
  is what to compare. The seeded fleet's times are all UTC, so the seed, its journal head,
  the SYN-04 pack and the static export are unchanged.
- The cue checker (`life.cue.problems`, the tests' oracle; no served answer reads it) reads a
  number in a not-known item's name as the name's: a 24-month or 2-year inspection with no
  completion on record, whose own cue "24-month insp: none recorded, not known" it refused
  for a missing unit, now passes. And a not-known cue carries no number of its own: an
  annual's not-known cue holding "12 days", which passed (the 12 of the sentence's
  12-calendar-month), and one holding "12 months", refused only for its unit, are each
  refused for carrying a number. The assistant's
  `aircraft_due` tool says "at that date" for a calendar inspection with no completion on
  record too; the tool description sent to the local model changes, no served answer does.
- An aircraft with no completed annual inspection on record no longer reads serviceable
  (closes #150). The annual inspection has a calendar limit only, and with nothing on record
  the engine left its item out, so the board read serviceable and the note said its interval
  was counted from zero time in service, which for a calendar limit counts nothing. Now the
  annual has an item in the not-known state with a sentence saying no completed annual
  inspection is recorded, so its interval has no date to count from; the board is not known
  with that sentence unless an open work order or a life limit reached or past grounds the
  aircraft; the due list, the evidence pack and the records summary carry it as any not-known
  item; the cues say none is recorded and that the inspection is not recorded, where they
  said time in service; and the note says the interval cannot be counted. The cue checker
  lets a not-known cue go without a unit only when it carries no number, and the assistant's
  `aircraft_due` tool tells the model that unknown also covers a calendar inspection with no
  completion on record. The 100-hour
  inspection is still counted from zero time in service with none on record. Not overdue:
  the records show that none was entered, not that none was done, and a not-known state is
  never a grounded-flight finding. A date before the first annual on record reads the same
  way. The seeded fleet records an annual for every aircraft that holds a maintenance record;
  SYN-06 and the two showcase aircraft hold none and read not known for that, as before, so
  the seed, its journal head, the SYN-04 pack and the static export are unchanged.
- A `uasw` command that writes, or a service stopping, closing its store beside a running
  service makes a write there wait about a tenth or two of a second where it waited up to the
  5 s busy timeout (closes #127). `Store.close()` folds the WAL without waiting for anything
  (`PRAGMA wal_checkpoint(PASSIVE)`, no write lock), then starts it over with `TRUNCATE`
  waiting no more than 100 ms (`CLOSE_WAIT_MS`) for the write lock and for reads of an older
  state, where the `TRUNCATE` it ran alone waited the 5 s busy timeout with the lock held. Once
  the `-wal` is past 4 MiB (`CLOSE_WAL_CAP`) as the close begins, the close tries again after
  each 150 ms pause (`CLOSE_GAP_MS`) for up to 3.5 s (`CLOSE_TRIES_MS`): the closing command
  then waits up to about 3.7 s, a write beside it about one try. Reads that leave no moment
  free of an older state, or writes landing in every pause, can still leave the `-wal` past the
  cap, growing by every command that writes, until a close finds one. Measured through `uasw
  serve` beside a `uasw record` closing while a reader in a third process held an older state:
  before this change 5 to 7 of 8 service writes sent as the close began were refused 503, each
  after waiting over 5 s; this version refused 0 and answered them in 0.16 to 0.23 s. LIMITS.md
  gives every run's figures and the SQLite builds whose busy handler sleeps whole seconds. A
  closed store is one file with the same bytes as before. A writer refused for the write lock
  is told what can hold it: `another connection held the store's write lock for longer than
  this write waits, a write or a checkpoint waiting for a read of an older state to end;
  nothing was written, so send it again`. `tests/test_close_without_waiting.py`,
  `tests/test_close_bounds_the_wal.py`, `tests/test_close_caps_the_wal.py`.
- `uasw-census px4-excerpt` refuses a ULog holding a parameter of a type the ULog format does
  not allow, any other than `int32_t` or `float`, in one line, exit 1, and makes no file or
  folder at `--dest` (closes #141 and #143): `refused: <file>: it holds a parameter of a type
  the ULog format does not allow ('double SOME_PARAM'); nothing is written`, every such
  parameter named with its type in file order, an initial parameter (P), a default (Q) or one
  changed in flight (P in the data section) alike. pyulog reads any declared type without
  marking damage and keeps no record of it, so its writer packed the value as `int32_t` or
  `float`, or raised. Outcomes that change, measured on the synthetic flown log with one
  parameter message added (Windows, Python 3.12.10 and 3.14.3, pyulog 1.3.0, 2026-10-28, each
  command in a process of its own): a `double` of 0.1, an `int64_t` of 2^31 - 1 or -2^31 and a
  `uint32_t` of 7, as P, Q or changed, 0.6.6 wrote back as `float` or `int32_t`, exit 0, with
  no word (0.1 read again as 0.10000000149011612), replacing an excerpt already at `--dest`; a
  `char[3]` or `uint32_t[2]` parameter, a `uint32_t` or `int64_t` of 2^31, a `char[3]`
  default and a changed `char[3]` or `int64_t` of 2^31 ended in pyulog's TypeError or
  struct.error traceback (17 to 24 lines), exit 1, making nothing. Unchanged: a log whose
  parameters are all `int32_t` or `float` is cut as before, byte for byte, its declared types
  kept; `uasw ingest`, `POST /ingest` and `uasw-census run` read every such log as before,
  since the declared type is noted where pyulog parses it, in the bounded reader, and only the
  cutter refuses by it; the 45 real public ULogs and the 10 DataFlash logs read to the same
  records and census probes, and none of the ULogs holds a parameter of another type (51,755
  initial, 7,456 default and 102 changed parameters over the 45, read from the message bytes).
  `tests/test_px4_excerpt_parameter_types.py`.

Known issues, not fixed in this release; each issue gives its figures.

Can read later than the records allow:

- #176 (in 0.6.6 too): with no `--at`, `uasw record` stamps an entry with the UTC time, and
  with no `--as-of`, `evidence`, `records`, `fleet-records` and `ask` count to the UTC date,
  so the machine's local date is lost. An annual inspection recorded at 22:00 on 2025-08-31 at
  -05:00 reads due by 2026-09-30, serviceable, on 2026-09-15, where its local date gives 15
  days overdue; a reading early in the day east of UTC counts to the day before. Give `--at`
  and `--as-of` with their offset.
- #169 (in 0.6.6 too): a log with no UTC start counts toward no part, so a part can read
  younger than it may be by that log's flight.
- #165: a store written before 0.6.7 that holds two live entries where the records allow one
  reads as it did, in seven shapes later than the entries stated last. LIMITS.md gives the
  repair for each.
- #153: flight no log covers adds no cycle, and counts toward the part fitted
  when the log before it started, so a cycle limit can read lower, and a part fitted between
  the two logs younger, than they may be.
- #87 (in 0.6.6 too): a log refused as damaged stores nothing, so its flight adds no cycle
  and its hours count only as far as a later log's lifetime counter covers them; the refusal
  says so.

Can read earlier, more used than the records allow:

- #172 (new in 0.6.7): the evidence pack's line for a part and an item's cue give the most
  hours a log of unknown flight time allows, without the least; the item's sentence gives
  both.
- #162 and #155 can show an aircraft unserviceable that is not: inspection hours
  filled in automatically do not follow a later change to the time in service before them, and
  a replaced flight controller's restarted counter is read as the old counter's total of flight
  no log covers.
- #154: the evidence pack and the records summary can give the time in service as not known
  beside a computed board, and count duplicate logs in their totals.

Wording, routes, speed and tests:

- #156: an inspection overdue within its tolerance puts the board at serviceable with deferred
  defects; the item itself says overdue.
- #166: after the earliest entry under an old correction of a correction is retracted, that
  chain cannot be superseded again: two refusals name each other. #167: two ledger refusals
  give no route, or a route that is itself refused.
- #170: a component's registration cannot be corrected with `--supersedes` (refused as already
  registered). Retract it and register the part again; a part already fitted has its install
  retracted before and fitted again after.
- #157: the records summary and the evidence pack take about 30 s for one aircraft with three
  years of daily logs, on read routes that need no token.
- #145: `uasw-census px4-excerpt` prints a refused key raw, so a key holding a newline or a
  control character breaks its one-line refusal; nothing is written.
- #128: some damaged PX4 ULogs are refused with a raw Python reason, or none; nothing from them
  is stored.
- #117: `serve` and `seed` on a store that holds data run the whole-file check twice before they
  start (measured for this release: two checks and one journal walk before `serve` answers,
  none for the twenty read requests after it), and the service runs it under the write lock
  at every checkpoint it makes.
- #118: a `seed` refused with 409 folds a sound `-wal` into the file and removes it.
- #135: no test checks that the time cap of `tests/capped.py` ends the child's own processes
  under `python -O`. A test gap, not a change in what the workbench does.

## 0.6.6 (2026-10-27)

What operators see change: a PX4 ULog whose `ver_sw_release` holds a value PX4 could not have
written is read as the same log without it, where 0.6.5 refused it in `uasw ingest` and
`POST /ingest` and counted it unreadable in the census, or gave it a version no firmware has;
and `uasw-census px4-excerpt` makes nothing at `--dest` when pyulog cannot write the excerpt
back, where 0.6.5 left a partial file there. The README shows how to load your own logs into a
store of their own. Every changed outcome below was measured on the synthetic flown log of the
tests (150.0 s of flight time) with one information or parameter message added, on 0.6.5 and on
this release's code, each command in a process of its own (Windows, Python 3.12.10, pyulog
1.3.0, measured 2026-10-27). The 45 real ULog files (44 distinct, the fixture excerpt among
them) and 10 DataFlash logs read to the same records and census probes as on 0.6.5, each log in
a capped process of its own. On a freshly seeded store, with the clock frozen, the 168 GET
answers captured (every GET route but `/metrics` and the docs pages, for each aircraft, entry
and component) and the 9 files `export-static` writes are what 0.6.5 gave apart from the
version string, and the SYN-04 pack and the 94-link journal head are the same.

- The firmware label is read from `ver_sw_release` only when it is an integer from 0 to
  2^32 - 1, the `uint32_t` PX4 writes, a bool excluded; any other value is read as a log
  without the message: firmware unknown, every other value the same (#140, closes #136).
  Outcomes that change:
  - `char[7]`, `float`, `double`, `uint32_t[2]` (any type pyulog keeps as raw bytes): 0.6.5
    refused the log, `uasw ingest` with `refused (422): ... not a readable PX4 ULog or
    ArduPilot DataFlash log ...` and exit 1, `POST /ingest` with 422 and Python's text
    "unsupported operand type(s) for >>", and the census probe failed with the same TypeError,
    so the flight counted toward no limit. Now `uasw ingest` stores it (exit 0), `POST /ingest`
    answers 201, and the census counts it, each with firmware unknown.
  - `bool`: 0.6.5 read "v0.0.0 (dev)"; now unknown.
  - an integer below 0 (`int64_t` -1): 0.6.5 read "v255.255.255"; now unknown.
  - an integer past 32 bits (`uint64_t` 2^32 + 0x010F02FF): 0.6.5 read its low 32 bits,
    "v1.15.2"; now unknown.

  Unchanged: a log without `ver_sw_release`, and a `uint32_t` or `int32_t` in range ("v1.15.2"
  for 0x010F02FF). `uasw-census px4-excerpt` cuts the `char[7]`, `float`, `double`, `bool`,
  `int64_t` and `uint64_t` shapes on both versions; the `uint32_t[2]` one is refused as below.
  `tests/test_firmware_field.py`.
- `uasw-census px4-excerpt` refuses a ULog holding an information message pyulog reads but
  cannot write back in one line, exit 1, and makes no file or folder at `--dest` (#140, closes
  #138): `refused: <file>: it holds an information message pyulog cannot write back
  ('uint32_t[2] some_key'); nothing is written`. Outcomes that change: an information message
  of type `uint32_t[2]` (under any key), `float[3]`, or a type name pyulog does not know
  (`vector3`). 0.6.5 ended in pyulog's KeyError traceback (18 lines), exit 1, with a 389-byte
  partial file at `--dest` that replaced an excerpt already there. `char[N]` and `uint8_t[N]`
  messages are cut as before. `tests/test_px4_excerpt_unwritable.py`.
- `uasw-census px4-excerpt` now makes the excerpt whole in memory before it writes anything,
  so any other failure of pyulog's writer makes no file or folder at `--dest` and leaves an
  excerpt already there as it was (#140). Outcomes that change: a parameter pyulog reads but
  cannot write back, `char[3]`, `uint32_t[2]`, an `int64_t` or `uint32_t` of 2^31, or a
  `char[3]` default. Both versions end in pyulog's TypeError or struct.error traceback, exit 1
  (#141, below); 0.6.5 also made the folders and a partial file at `--dest` (389 or 451 bytes
  for the flown log, by where the message sits among its parameters), replacing an excerpt
  already there, and 0.6.6 makes nothing.
- README (#139): "Try it" shows how to load your own logs into a store of their own with
  `--db`, apart from the demo fleet `uasw seed` and `uasw serve` put in the default store. It
  gives the line that activates the environment in bash, cmd and PowerShell, chains no commands
  with `&&`, which Windows PowerShell 5.1 cannot parse, names
  `python -m uas_workbench.service.cli` for a system that blocks the `uasw` launcher, says what
  to do where Python is older or named `python3`, puts no comment after a command past the
  shell name beside each activation line, as cmd would pass the words after `#` to the
  command, and counts the demo fleet as 7 synthetic aircraft plus 2 real ones. The
  recording lines under "Run it" name that store with `--db` on every line, one command per
  line, and run as written in order. `tests/test_front.py` holds the README to all of it,
  every `record` and `ingest` line off the demo store included.
- LIMITS.md gives the #134 read times of the 0.6.5 release measurement, the figures of the
  0.6.5 section above, in place of those measured while #134 was built (85b76d4). Text only.

Code that changed: `firmware_version` in `census/px4.py`, which the flight reader and the
census probe both call, and `census/excerpt.py` and `census/cli.py` for the excerpt cutter;
nothing else under `src` but `__version__`.

Known issues, not fixed in this release:

- #141: `uasw-census px4-excerpt` on a ULog holding a parameter pyulog reads but cannot write
  back (`char[3]`, `uint32_t[2]`, an `int64_t` or `uint32_t` above 2^31 - 1, or such a
  default) ends in pyulog's traceback, exit 1, in place of a one-line refusal. Nothing is
  written at `--dest`, and an excerpt already there is kept. PX4 writes only `int32_t` and
  `float` parameters, so this takes a log from another writer; the flight reader reads such a
  log as usual.
- #128: some damaged PX4 ULogs that still frame are refused with a raw Python reason, or none,
  in place of the damaged-log sentence; nothing from them is stored, only the words are wrong.
- #127: a write through the service can be refused 503, "another write held the store for
  longer than this one waits", when no write held it: another connection was closing, and its
  closing checkpoint was waiting for an older reader. Nothing is written, so the write can be
  sent again.
- #117: the whole-file check runs twice when `serve` or `seed` opens a store that holds data,
  and under the write lock at every checkpoint the service makes.
- #118: a `seed` refused with 409 because the store holds data folds a sound `-wal` into the
  file and removes it.
- #135: no test checks that the time cap of `tests/capped.py` ends the child's own processes
  under `python -O`; the memory cap set by the same call is covered. A test gap, not a change
  in what the workbench does.

Each of #141, #128, #127, #117 and #118 is in 0.6.5 too.

## 0.6.5 (2026-10-27)

What operators see change: `uasw-census run` and `uasw-census px4-excerpt` read a PX4 ULog as
`uasw ingest` does, so a log pyulog marks corrupt is counted as unreadable, or refused in one
line, at once, where 0.6.4 read on; a ULog ending in a zero run of 64 KiB or less is read once,
where 0.6.4 read it twice when pyulog marked it corrupt; and `uasw ingest` and `POST /ingest`
refuse as damaged one shape of log that 0.6.4 stored, or refused with another reason (below).
The 45 real ULog files (44 distinct, the fixture excerpt among them) and 10 DataFlash logs read
to the same records and census probes as on 0.6.4, each log in a capped process of its own. On a
sound store, with the clock frozen, the 184 GET answers captured (every GET route but `/metrics`
and the docs pages, each aircraft, with and without `as_of`) and the 9 exported files are what
0.6.4 gave apart from the version string.

- `uasw-census run` and `uasw-census px4-excerpt` stop where pyulog marks a ULog corrupt (#133,
  closes #132). With 64 KiB of 0xFF bytes among a log's definitions, `uasw-census run` over that
  log and a sound one finished in 0.45 s, counting the first as unreadable with the damaged-log
  sentence and the sound one as before, and `uasw-census px4-excerpt` printed one `refused:`
  line, exited 1 and wrote nothing, in 0.23 s; on 0.6.4 each was still reading when a 30 s cap
  stopped it (Windows, Python 3.12.10, pyulog 1.3.0, each command in a capped process of its
  own, measured 2026-10-27). The census and the excerpt cutter now read a file through the
  flight reader's own path, each for its own topics, so all three read a log ending in zero
  bytes as the log cut where they begin. pyulog checks a data message's size only for a topic
  it is asked for, and the census asks for two the flight reader does not (`esc_status`,
  `actuator_outputs`), so damage inside a message that still frames can be found by one reader
  and not the other (LIMITS.md).
- `uasw ingest` and `POST /ingest` refuse as damaged a log of none of the topics they read in
  which pyulog finds damage only on reading it whole (#133). 0.6.4 stored such a log as a
  flight with every value unknown when it also held sound data of that topic, and refused it
  with "holds a header but no recorded data" when the damaged message was all it held. A real
  log does not reach this read: each holds data of a topic the flight reader reads.
- A PX4 ULog ending in a zero run of 64 KiB or less is read once (#134, closes #129), where 0.6.4
  read it whole, to learn whether pyulog marks it corrupt, and when it did, again to where the
  zeros begin.
  On the largest real log (246 MB) with 4096 zero bytes appended, medians of three single reads
  interleaved, each in a capped process of its own: 2.64 s where 0.6.4 took 5.30 (Python
  3.12.10), 2.37 s where 0.6.4 took 4.61 (3.14.3). Every read gave the same span, 5157.39927 s,
  and peak commit memory was 41 to 43 MiB on both; the same log as it is reads in 0.6.4's time
  (2.68 s against 2.68 on 3.12, 2.24 against 2.25 on 3.14; Windows, pyulog 1.3.0, measured
  2026-10-27). A log pyulog reads whole without damage is read once, as on 0.6.4, plus a small
  file of the log's formats, subscriptions and last messages that pyulog reads to decide
  (LIMITS.md).
- Tests (e1e68bd): `tests/capped.py`, which runs a crafted read in a child process capped in
  memory and time, sets the cap by calls it checks, where it set it in `assert` statements that
  `python -O` skips with their calls; the census reader's `-O` cases now run capped too, and
  `test_a_child_run_with_python_O_is_capped_too` covers it. Nothing under `src` changed.

Known issues, not fixed in this release:

- #136: a PX4 ULog whose `ver_sw_release` information message is not an integer (text, a
  float, or a type pyulog does not know) is refused by `uasw ingest` and `POST /ingest`, and
  counted as unreadable by the census, with Python's own text as the reason ("unsupported
  operand type(s) for >>"), though the rest of the log reads; nothing is stored. PX4 writes the
  field as `uint32_t`. Measured on this release's code, on 0.6.4 and on 0.1.0.
- #128: some damaged PX4 ULogs that still frame are refused with a raw Python reason, or none,
  in place of the damaged-log sentence; nothing from them is stored, only the words are wrong.
- #127: a write through the service can be refused 503, "another write held the store for
  longer than this one waits", when no write held it: another connection was closing, and its
  closing checkpoint was waiting for an older reader. Nothing is written, so the write can be
  sent again.
- #117: the whole-file check runs twice when `serve` or `seed` opens a store that holds data,
  and under the write lock at every checkpoint the service makes.
- #118: a `seed` refused with 409 because the store holds data folds a sound `-wal` into the
  file and removes it.
- #135: no test checks that the time cap of `tests/capped.py` ends the child's own processes
  under `python -O`; the memory cap set by the same call is covered. A test gap, not a change
  in what the workbench does.

Each of #136, #128, #127, #117 and #118 is in 0.6.4 too.

## 0.6.4 (2026-10-23)

What operators see change: a PX4 ULog that pyulog marks corrupt is refused with nothing stored,
where 0.6.3 stored the flight read from what pyulog could parse; a ULog that ends in zero bytes
reads as the log cut where they begin; a ULog whose format definitions declare more than the
reader lays out is refused before pyulog lays it out; and the workbench needs pyulog 1.3.0 or
later, which an existing install gets only when it is installed again (`python -m pip install
-e .`). pyulog 1.3.0 reached PyPI on 2026-10-20 at 14:34 UTC, and 0.6.3 allowed it: an install
of 0.6.3 made since then holds 1.3.0, on which 0.6.3 also stored a log whose format definition
or subscription was damaged, which 1.2.4 refused, as a flight missing that topic. A flight 0.6.3
stored from a damaged log stays in the store: this release reads new logs and does not look
again at flights already stored. The 46 real logs measured (45 distinct, 2.29 GB) read to the
same records as on 0.6.3, and so do 45 of them with 4096 zero bytes appended; the fixture
excerpt with zeros appended reads 2 ms shorter (below). On a sound store, with the clock frozen,
every GET answer and every exported file is what 0.6.3 gave apart from the version string.

- A PX4 ULog that pyulog reports damaged is refused with nothing stored (`POST /ingest` 422,
  `uasw ingest` exit 1), as a damaged DataFlash log is (#120). Why: pyulog skips what it cannot
  parse and reads on, so the record built from the rest is not the flight. On 1.3.0 a damaged
  definition or subscription drops its topic (the record then said "no vehicle_land_detected
  topic" of a log that held it), and damaged data framing changed flight time or landings in
  18 and the span in 13 of 58 damaged copies, down to 17.1 s of a 204.3 s log. The read ends
  where pyulog marks the file, and pyulog's public `file_corruption` is checked after a whole
  read as well, so a pyulog that stopped setting the private attribute the read watches still
  has such a log refused, read to its end, not stored. What pyulog does not see is not refused:
  a value damaged inside a message that still frames reads as written (LIMITS.md).
- A PX4 ULog that ends in zero bytes, as one still being written when the power went can, reads
  as the log cut where they begin, to its last whole message before them (closes #122). A
  message that runs into the zeros is dropped, as a cut log drops its cut message, where 0.6.3
  read it whole with its missing bytes taken from the zeros: a battery_status sample cut in half
  stored -50.0 mAh for a flight of 475.0. One shape cannot be told apart and is still read
  whole: a message cut after its 3-byte header and followed by exactly the zero bytes it lacks,
  or by one or two more, which pyulog reads as undamaged (LIMITS.md). A whole last message
  whose own last bytes are zero is dropped too when zeros follow it, since its bytes are those
  of a cut one: the PX4 fixture excerpt with zeros appended reads 2 ms shorter. A zero run
  longer than 64 KiB is not read at all. The cost: a log with a small zero tail now reads in
  about twice 0.6.3's time, because it is read twice (#129), once whole to learn whether pyulog
  sees damage in it and then again to where the zeros begin. On the largest real log (246 MB)
  with 4096 zero bytes appended, single reads took 5.9 to 7.1 s, where 0.6.3 took 2.9 to 3.7. A
  longer zero run is read once and costs less than on 0.6.3, which walked it: with 16 MiB of
  zeros, 2.9 to 3.5 s where 0.6.3 took 13.8 to 15.0. The same log as it is reads in the time
  0.6.3 took, 2.9 to 3.4 s against 2.7 to 3.6 (Windows, Python 3.12, pyulog 1.3.0, each read
  in a process of its own, measured 2026-10-23).
- The workbench needs pyulog 1.3.0 or later (closes #121), because on 1.2.4, which 0.6.3
  allowed, a log only 139 bytes long whose format definition declares an array of 10 million
  elements took 33 s to read, where 1.3.0 refuses it at once. An existing install keeps 1.2.4
  after a `git pull`, and nothing reports it, until it is installed again (`python -m pip
  install -e .`), which fetches 1.3.0. On 1.3.0 alone a log of many large fields, or of nested
  ones, takes time and memory that grow with the elements it declares; the bounds below cap them.
- A PX4 ULog whose format definitions declare more than the reader lays out is refused in one
  line naming the bound, with nothing stored (`uasw ingest` exit 1, `POST /ingest` 422, the
  census an unreadable log), before pyulog lays it out (closes #125): past 1,048,576
  definitions, fields and elements in one read, past 33,554,432 characters of element names,
  or with definitions nested more than 16 deep or in themselves. A 120-byte log could declare
  4.3 billion elements, and a definition holding itself ended in a RecursionError. A log pyulog
  marks corrupt is refused without pyulog reading on: 8 MiB of 0xFF bytes after a log's first
  messages and a subscription took 0.6.3 220 to 256 s, ending in "holds a header but no
  recorded data", and 64 KiB or more of them among a log's definitions 0.6.3 never finished
  reading (pyulog 1.3.0 reads the same headers again without end); each is now refused as
  damaged in under 1 ms of reading (measured 2026-10-24 and 2026-10-25). The 45 distinct real
  logs reach at most 20,344 elements, 440,552 characters and depth 2 (LIMITS.md).

Known issues, not fixed in this release (each is in 0.6.3 too):

- #127: a write through the service can be refused 503, "another write held the store for
  longer than this one waits", when no write held it: another connection was closing, and its
  closing checkpoint was waiting for an older reader. Nothing is written, so the write can be
  sent again. With a reader open and the default 5 s wait, 4 of 7 such writes were refused
  after 5.6 s on 0.6.4's code and 4 of 4 on 0.6.3; with no reader open, the write landed in
  0.02 s.
- #128: some damaged PX4 ULogs that still frame are refused with a raw Python reason, or none,
  in place of the damaged-log sentence; nothing from them is stored, only the words are wrong.
  Of 5,592 copies of the synthetic flown log with one byte changed, 162 were refused that way,
  72 of them with an empty reason from the assert at `flight/px4.py:132`.

## 0.6.3 (2026-10-20)

What operators see change: every command that opens an existing store checks the file whole
with SQLite's `PRAGMA integrity_check` before it reads or writes, where 0.6.2 checked nothing
at the command line, and a file that fails is one `refused (503)` line, exit 1, with nothing
read from it as records and nothing written. The commands that only read, `verify` included,
leave a `-wal` a hard stop left beside the store as they found it, where 0.6.2's folded it
into the file and removed it as they closed. A store whose `-shm` cannot be written is one
refusal line, where 0.6.2 ended ten of the eleven commands that open a store in a traceback:
that defect is in 0.6.2 too, not one this release brought. The cost is the check's time,
which follows index keys stored out of their rows' order more than the store's bytes: about
1 ms on the seeded store and 1.5 s on 538 MiB of 800,000 work orders, but 6.3 s on a
113.7 MiB store of 795,000 small rows indexed in random order, where every command took
about 6 s to start (0.4 s on 0.6.2), `serve` and `seed` about 12 s (1.1 and 0.8 s), since on
a store that holds data they check it twice (#117), and a running service held requests
about 6 s after each change from outside and at each of its own checkpoints (0.3 s on
0.6.2). Beside a kept
`-wal` the refusal says where the damage is when it can tell and says when it cannot, and in
one narrow shape it still names the file for damage held only in the `-wal` (below). On a
sound store, with the clock frozen, every GET answer and every exported file is what 0.6.2
gave apart from the version string and the demo page's new opening card.

- A store file damaged at rest is refused by every command that opens it (closes #104,
  closes #105, closes #107): `seed`, `serve`, `ingest`, `record` and `record retract` run the
  check when they open an existing store, `verify` before its walk, and `records`,
  `evidence`, `fleet-records`, `export-static` and `record history` as they open it, so a
  file that fails is one `refused (503)` line naming SQLite's finding, exit 1, the file byte
  for byte as it was. In 0.6.2 `record` and `ingest` wrote and exited 0 when the damage
  missed the pages they read; `verify` reported the journal intact on a file whose `aircraft`
  page, an index or `sqlite_sequence` was overwritten, or one of whose index keys was edited
  in place; and on that edited key the five commands that only read wrote their output and
  exited 0. The check took 0.7 to 0.9 ms on the seeded store, 25 to 27 ms at 9.7 MiB and
  0.24 to 0.27 s at 84 MiB of the seeded store's own kind of rows and 1.48 s at 538 MiB of
  800,000 work orders, but 6.3 s at 113.7 MiB of 795,000 rows of 60 bytes indexed in random
  order, where `record history` and `record` took 6.1 s each against 0.39 and 0.45 s on
  0.6.2; on a like store (113.8 MiB, a 5.7 s check) `serve` and `seed`, which on a store that
  holds data run the check again at the checkpoint after their seed finds the store full
  (#117), took 12.0 and 11.7 s against 1.05 and 0.83 s. A row rewritten inside a well-formed
  page still passes
  it.
- The commands that only read leave a hard stop's `-wal` as they found it (closes #107):
  `records`, `evidence`, `fleet-records`, `export-static`, `record history` and `verify` fold
  no `-wal` holding anything into the file and remove none, whether they answer or refuse;
  only the `-shm`, SQLite's index of the `-wal`, is rebuilt. In 0.6.2 each of the six folded
  a hard stop's `-wal` into the file and removed both side files as it closed, damaged file
  or not (measured on a sound store with three entries only in its `-wal`: the file grew from
  118,784 to 126,976 bytes and stood alone). A command that writes still folds a sound
  store's `-wal` in. They also no longer wait out the 5 s busy timeout as they close beside a
  write lock held by another connection: `verify`, `record history` and `records` took 0.4
  to 0.6 s there, where they took 5.9 to 6.1 s.
- Beside a `-wal` a hard stop left, the at-rest refusal keeps the `-wal` as it was, with its
  `-shm` beside it, and says what to do with them (closes #108, closes #111): move the file, its `-wal`
  and its `-shm` aside together, then put a good copy where the file was, since a good copy
  put beside the kept `-wal` takes its pages in (measured: a good copy of 61 entries and 95
  links came back with 63 entries, its own entry gone, and `verify` called it intact at 97
  links). The store cannot tell a `-wal` written against another file from its own, so
  moving the three aside together is the only protection. The line also says where the
  damage is: in the file, or only in the `-wal` when the file alone, read in SQLite's
  `immutable` mode, passes. Beside a fold of the `-wal` into the file that a hard stop cut
  short or a reader of an earlier state held back, the file alone can fail with nothing
  damaged, and the line says it cannot be told whether the damage is in the file or in the
  `-wal`, naming those two causes. Two limits remain. Where a page's content happens to equal
  an earlier version of it, a fold not begun can read as part of one, and the line says it
  cannot tell where it could have named the file. And where a fold had copied a single page
  (page 1) into the file and that page's copy in the `-wal` was damaged afterwards, the file
  reads as no fold begun, and the line names the file for damage held only in the `-wal`.
- A store whose `-shm` cannot be written is one `refused (503)` line naming the side files
  that cannot be written (closes #112), from every command that opens a store, with the three
  files as they were and nothing made. In 0.6.2, on a read-only store whose side files were
  read-only too, `seed`, `serve`, `record`, `record retract`, `verify`, `record history`,
  `evidence`, `records`, `fleet-records` and `export-static` ended in a `RuntimeError`
  traceback and `ingest` in SQLite's own "attempt to write a readonly database" (measured on
  0.6.2 and on this release, all eleven). A read-only `-wal` beside a writable `-shm` is read
  as before.
- The running service checks the store file whole too (closes #107, closes #113): a file
  changed under it is checked with `integrity_check` rather than 0.6.2's `quick_check`, and
  `GET /journal/verify` runs it before its walk, so the service no longer answers `ok: true`
  on, or writes an entry into, a file one of whose index keys was edited, as 0.6.2 did. While
  a check runs, every read and write that meets the change waits for its verdict, so on a
  store whose check takes seconds each change from outside (another `uasw` command's
  commit) and each of the service's own checkpoints, every 200 of its writes and after each
  batch, holds
  them for the check's time: on the 113.7 MiB store above one `/health` took 6.0 s beside a
  `uasw record` and the 200th write took 6.1 s, where 0.6.2 took 0.26 and 0.3 s. A damaged
  file whose `stat` looks as last seen is checked again only after nine times its last
  check's time, never less than a second, where 0.6.2 checked it each second with
  `quick_check`; so the checks take at most a tenth of one core, and on 86 MiB of 795,000
  indexed rows (a 4.0 s check) the service took 14 and 18 % of one core with 20 and 100
  `/health` requests a second sent, request handling included, where a one-second wait let
  the same check take 81 and 85 %. The trade-off: damage, a good copy restored in place that
  changes the file's `stat`, and a restart with a good copy are still seen at the first
  request, but a good copy restored in place that one `stat` cannot tell from the damaged
  file waits up to max(1 s, 9 × the check's time) plus one check: 34.6 s on that 4.0 s check,
  up to 70 s on a 7 s one. Restoring with the service stopped, as LIMITS.md asks, has no such
  wait.
- The page `uasw export-static` writes opens with a card that says what the workbench is, who
  it is for, what it does not do and where its limits are written, and the README opens the
  same way, with the steps to try it. With the clock frozen and the commit fixed, the other
  eight files of the export, and 220 answers to the GET routes on the seeded store (`/metrics`
  without its clock and garbage-collector lines), are what 0.6.2 gave, byte for byte apart
  from the version string.

## 0.6.2 (2026-10-18)

What operators see change: a `.bin` holding a format definition whose length is not its
format's is now refused, a log stored before this release included. Sending such a log again
answers 422 from `POST /ingest`, where 0.6.1 answered 409 "already stored", and `uasw ingest`
prints `refused (422)` and exits 1, where 0.6.1 logged it as already stored and exited 0; the
copy already stored stays stored and counted. A write sent without the write token, or from
another machine when no token is set, is refused (401 or 403) from its headers alone, before
the service reads a byte of its body. A log over 512 MiB is refused (413) before any reader
opens it; `UASW_MAX_LOG_MIB` sets another limit. A write through the service reads and folds
the ledger once for the `/metrics` gauges, no longer twice per aircraft (94 ms a
`POST /entries` at 3,000 entries on the seeded fleet, 506 ms before). The store folds its own
WAL into its file every 200 of its own commits and after each batch and checks the file after
each such checkpoint, so damage landing during one is refused with the 503 naming the cause;
that checkpoint waits, up to the 5 s busy timeout, for the reads already under way, and the
write that runs it and the writes sent meanwhile answer only then. Open: uploads read at the
same time each hold their reader's memory, and nothing bounds how many (#96). The version
string is 0.6.2 wherever it is reported (`/health`, the OpenAPI document, the evidence pack,
the records summaries and their pages); apart from it, the refusals above and the `/metrics`
gauges after two writes answered at once, every response on a clean store is what 0.6.1
gave, the SYN-04 evidence sample keeps
`3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf` and a fresh seeded store's
journal head is `c7726f26f1d1fddd45c679b1207d1eb0cebdf9c14b682f06c28d2d48d4384991`.

- Damage landing during the store's own checkpoint is refused whatever the clock says
  (closes #95). The checkpoint's write stamps the store file with the system clock, whose
  tick is about 15 ms on Windows, and a checkpoint that wrote no page past the end of the file
  within the tick of the change last seen left the file looking as last seen, so no check
  ran: `/health`, the board's reads and `POST /entries` then answered 503 with SQLite's own
  "database disk image is malformed" rather than the 503 naming the cause, and no entry was
  written. 0.6.1 was open to it too: the checkpoint SQLite made on the store's own commit
  could land within the tick of the change last seen in the same way (with the tick set back
  as the test sets it, 0.6.1 gave the same 503s). The store now checks its file
  after every checkpoint that folded own commits, whether or not its two looks differ, which
  is every checkpoint it runs; that is the one check such a checkpoint already cost, and
  nothing on the read path changes. Measured on main 382767a (Windows): the two looks were 12
  to 66 ms apart at the same size in 60 of 60 runs of the test, which passed every run with
  the machine's clock ticking at about 1 ms. The test's other failure was its own: a restore
  landing within the tick of the damage, at the same size, is seen only within a second, as
  LIMITS.md says; the tests now set each restore apart. Damage to a page the `-wal` file holds
  a newer copy of still passes the check (LIMITS.md). On a sound store no response, record,
  pack or hash changes.
- A write through the service no longer reads and folds the whole ledger twice per aircraft
  for the `/metrics` gauges (closes #92): the gauges are computed in one snapshot at one
  time for the whole fleet, one read and one fold, and one refresh runs at a time, so two
  writes answered at once can no longer leave the older state's gauges standing. Through
  `uasw serve` on the seeded fleet a `POST /entries` took 506 ms at 3,000 entries and 1.80 s
  at 10,000; now 94 ms and 0.32 s (Windows, Python 3.12). The board's own responses
  (`/aircraft`, `/fleet/due` and the rest) still read and fold the ledger twice per aircraft
  per request (LIMITS.md). Apart from that race, gauge values and every response are
  unchanged.
- A `.bin` holding a format definition whose length is not 3 plus the size of its own format
  is refused in one line (`uasw ingest`, exit 1) or one 422 (`POST /ingest`) naming the
  definition's offset, before pymavlink reads it, and nothing is stored (closes #88). Before,
  pymavlink printed a line on standard error and one on standard output for every message of
  that type it read (19,997 on each for 2 MB) and the log was stored. The same walk that frames
  the file (#85) checks each definition it meets, the quiet tail included, and a definition is
  refused even with no message of its type after it; a format character pymavlink has no size
  for is refused there too. All 1,413 definitions in the 13 real logs fit, and their records
  are unchanged. A log stored earlier that holds such a definition stays stored and counted;
  sending it again is now this refusal (422, exit 1), where 0.6.1 answered 409 "already
  stored" to `POST /ingest` and `uasw ingest` logged it as already stored and exited 0.
- A log over 512 MiB is refused, and an upload is no longer held whole in memory (closes
  #89). `POST /ingest` answers 413 and `uasw ingest` prints `refused (413)` with the same
  sentence, before any reader opens the log. The default is about twice the largest real log
  read here (246 MB of PX4 ULog); `UASW_MAX_LOG_MIB` sets another whole number of MiB, and one
  that is not a whole number above 0 is refused (422) before `uasw ingest` or `uasw serve`
  opens anything. The service runs the write check (the token, or this machine when no token
  is set), then checks the declared length, before reading a byte of the body, and counts a
  body with no declared length as it arrives, so up to the limit and 1 MiB of it is spooled to
  disk, then deleted, before its 413; before, FastAPI read the whole form to disk before the
  write check ran. A client that goes on sending after a refusal from its headers has the rest
  read and dropped by the HTTP server, none of it reaching the service. The route copies the
  upload a MiB at a time: 200 MiB raised the service's peak memory 4 MB, not 211 MB; an
  accepted 80 MB DataFlash log still raises it about 120 MB, which is pymavlink's index of it,
  and logs read at the same time add up (#96). A copy that fails answers 503 and removes its
  temporary file, which it left behind before. `POST /entries` runs the write check before
  reading its body too: FastAPI read a JSON body whole into memory first, so 300 MiB sent
  without the token raised the service's peak memory about 950 MB before its 401; now 0 MB.
  A writer's own entry still has no size limit (LIMITS.md). No response, record, pack or hash
  changes.
- The store's own checkpoints are no longer taken for changes from outside (closes #79). Its
  writing connection no longer checkpoints on its own; the store folds the WAL into its file
  every 200 of its own commits and after each batch, looks at the file right before and right
  after, and checks it once, on the writer, after every such checkpoint (#95, above), with no
  connection opened afresh and no kept answer computed again. Its checkpoint waits, up to the
  5 s busy timeout, for the reads already under way to end, so the whole WAL is folded and
  starts over; one that waits for no reader let the `-wal` file grow with every write while
  threads kept reading. The wait holds the store's write lock, so the write that runs the
  checkpoint and every write through the service sent meanwhile answer only when that read
  ends or the timeout passes (3.4 s behind a read held 3 s, measured through `uasw serve`).
  Before, each checkpoint SQLite made on the store's commits, on nearly every commit while
  readers kept the WAL from starting over, cost a check that every read meeting it waited for,
  every connection opened afresh and the journal walked again: 113 and 227 checks in 6,000
  writes beside two reading threads, now 30 checks and none of the rest, the `-wal` file at
  3.7 MiB. A change from outside, another `uasw` command's commit and checkpoint included, is
  checked as before. LIMITS.md also says that damage to a page the `-wal` file holds a newer
  copy of passes the check (on 0.6.1 too). No response, record, pack or hash changes.

## 0.6.1 (2026-10-13)

What operators see change: some `.bin` logs that 0.6.0 stored are now refused. A log
behind noise, or damaged inside, was read from the next sync pair pymavlink met and stored as a
flight; it is now refused in one line or one 422 naming the offset, and nothing of it is
stored. Its flight then adds no cycle, and its hours come back only as far as a later log's
lifetime counter covers them; the refusal says so, and issue #87 asks for a way to record such
a flight by hand. A refused `uasw ingest` or `uasw record` on a path with nothing at it no
longer leaves an empty store there. Two limits are open: a definition whose length disagrees
with its own format still prints a line per message and is stored (#88), and `POST /ingest`
holds the whole upload in memory with no size limit (#89). The version string is 0.6.1
wherever it is reported; apart from it and the refusals above, every response on a clean store
is what 0.6.0 gave, the SYN-04 evidence sample keeps
`3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf` and a fresh seeded store's
journal head is `c7726f26f1d1fddd45c679b1207d1eb0cebdf9c14b682f06c28d2d48d4384991`.

- `uasw ingest` and `uasw record` refused on a path with nothing at it make no store there
  (closes #83): each made an empty store first, which `uasw verify` then called intact.
  `ingest` reads its logs before it opens the store, so logs that are all refused leave an
  existing store unopened too (so such an ingest neither reports a store it could not open nor
  migrates a 0.5.x store; the first log that reads does both); `record` checks an entry
  against an empty store before it makes the file. A write that is accepted makes the store as
  before, and nothing is ever removed. `uasw --help` now says where the `--fixtures` default
  comes from, and LIMITS.md gives the 2.4 s walk where one line still said 3.9 s. No response,
  record, pack or hash changes.
- A `.bin` that does not frame as DataFlash messages from its first byte is refused in one line
  (`uasw ingest`) or one 422 (`POST /ingest`) naming the offset, before pymavlink reads it
  (closes #85): bytes that are not a message, a type no definition names, a definition shorter
  than its header. One definition then 4 MiB of zeros printed 4,193,778 `bad header` lines first;
  noise before a log, or damage inside one, was read past from the next sync pair and stored.
  Real logs read to the same records; the last 527 bytes of a log stay pymavlink's to skip.
  The refusal says that nothing of the log is counted: its flight adds no cycle, and its hours
  only as far as a later log's lifetime counter covers them (recording them by hand is issue
  #87). A test compares the check with the pymavlink installed, so a release that frames
  differently fails it.

## 0.6.0 (2026-10-13)

What changed in behaviour is the store. Every ledger entry and flight record is linked into a
hash-chained write journal that `uasw verify` and `GET /journal/verify` walk; the store file is
in SQLite's WAL mode; each thread reads on a connection of its own, so a request served beside
another no longer answers with the other query's rows (the known issue in the v0.5.2 notes);
two writers, two threads or two processes, are checked one after the other; a seed is one
transaction; and a store that is busy, damaged, missing or holds a record it cannot read, each
of which ended in a traceback, a 500 or a wrong answer, is refused with one `refused (NNN)`
line or a 503 (what remains of issue #73 is listed there). New are the draft
records summaries against UAS.SPEC.050(1)(g), for one aircraft and for the fleet. The version
string is 0.6.0 wherever it is reported (`/health`, the OpenAPI document, the evidence pack, the
records summaries and their pages); apart from it and what each item names, every
response on a clean store is what 0.5.2 gave, the SYN-04 evidence sample keeps
`3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf` and a fresh seeded store's
journal head is `c7726f26f1d1fddd45c679b1207d1eb0cebdf9c14b682f06c28d2d48d4384991`. A store
0.5.x wrote is journaled when 0.6.0 first opens it; a row 0.5.2 writes to it afterwards has no
link and breaks the journal (`LIMITS.md`). `tests/test_version.py` now also holds the newest
section of this file to the version the code reports, with its date.

- CI runs the check job's steps on Windows too, on Python 3.12 and 3.14 (#67): the jobs
  `windows (3.12)` and `windows (3.14)`, beside check, container and browser on Linux.
- A store file damaged while `uasw serve` runs is refused with 503 naming the cause, never
  served from memory and never a 500 (part of #73). SQLite does not see a file changed
  outside it, so a store overwritten, truncated or with its pages overwritten under a running
  service was answered 200 on every read and 201 on every write (onto the damaged file), with
  `/health` "ok"; truncated or overwritten, the first page read from disk gave a 500; and
  restored from a good copy, 16 of 22 reads still answered 500 from the pages read meanwhile.
  The store now looks at its file (one `stat`) before every read and write and, when it
  changed outside SQLite, runs `PRAGMA quick_check`: damaged, replaced or removed, every route
  that reads or writes the store answers 503 naming why, `/health` included, nothing written
  (`StoreDamaged`), and while the check runs every other read and write waits for its verdict;
  restored in place, every connection is opened afresh and every kept answer computed again
  (labels carry a connection generation), and it serves and writes again, unless the service
  had writes waiting in its `-wal` file, which SQLite lays over the restored copy (restore
  with the service stopped).
  Anything else SQLite refuses on the file is a 503 with SQLite's sentence. No response,
  record, pack or hash changes on a sound store: the SYN-04 evidence sample keeps
  `3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf`, the seeded journal head
  stays `c7726f26f1d1fddd45c679b1207d1eb0cebdf9c14b682f06c28d2d48d4384991`, every GET on a
  clean store and the exported site are byte for byte what they were with the clock masked.
- A command that only reads refuses a store that does not exist, and tests that launch
  `uasw` run the code under test (part of #73). `uasw verify` given a mistyped `--db` made an
  empty store there and answered that its journal was intact, exit 0; `verify`, `records`,
  `evidence`, `fleet-records`, `export-static`, `record history` and `record retract` now
  refuse a path with nothing at it in one `refused (404)` line and make no file or folder,
  while `seed`, `serve`, `ingest` and `record` still make the store on first use.
  `export-static` on a store without the seeded fleet's SYN-04 ended in a `KeyError`
  traceback and is now one `refused (409)` line. The default `--fixtures` is the folder
  beside the code when it exists, so a seed run from another working folder of a checkout
  or an editable install keeps the two showcase aircraft (9, not 7); `UASW_FIXTURES` still
  overrides it, and a seed with no fixtures says so in the log. Tests that launch `uasw`
  processes ran whatever `uas_workbench` the child found first, so with a relative
  `PYTHONPATH` and the child in another folder they checked another checkout's code;
  `tests/child_code.py` puts the code under test first on `PYTHONPATH`, every entry
  absolute, and the suite fails before any test when a child would still import other code.
  No response, record, pack or hash changes: the SYN-04 evidence sample keeps
  `3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf`, the seeded journal
  head stays `c7726f26f1d1fddd45c679b1207d1eb0cebdf9c14b682f06c28d2d48d4384991`, every GET on
  a clean store and the exported site are byte for byte what they were with the clock masked.
- A seed is one transaction, and no `uasw` command ends in a traceback on ordinary bad input
  or state (closes #72). `uasw seed` and the seeding `uasw serve` does on first start wrote
  about a hundred commits: a seed refused partway left part of the fleet, a second seed ended
  in a `DuplicateFlight` traceback, and `uasw serve` did not seed a store with flights, so a
  partial store stayed partial. A seed now runs in `Store.batch()`, which takes the store's
  lock and SQLite's write transaction before it looks at the store and commits or rolls back
  everything together: refused or failing partway it writes nothing, it writes only to a
  store that holds nothing, `uasw seed` on any other store is one `refused (409)` line, and
  two seeds of one new file at once seed it once; it holds the write lock about 10 ms where
  its commits took about 0.4 s. A sweep of every command found more tracebacks, now each one
  `refused (NNN)` line and exit 1: a store file that is not a database, is truncated, is a
  directory, or is read-only when written (503), or sits under a file (503 for a command that
  writes; a command that only reads answers 404, as for any path with nothing at it); a `--at` or `--as-of`
  that is not a date (422); an output path that cannot be written (422). No response, record,
  pack or hash changes: the SYN-04 evidence sample keeps
  `3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf`, the seeded journal head
  stays `c7726f26f1d1fddd45c679b1207d1eb0cebdf9c14b682f06c28d2d48d4384991`, and every GET on
  a clean store is byte for byte what it was with the clock masked.
- A store another connection holds is waited for, then refused whole, never with a traceback
  or a 500 after a commit (closes #69 and #70). An ingest writes a new aircraft's row and its
  flight in one transaction, where a writer taking the store between the two commits left a
  500 with the aircraft row written and no flight; an ingest that waits past the 5 s busy
  timeout answers 503 (`refused (503)` per log on the command line, the next log still
  tried), nothing written. The first open of a store 0.5.x left failed at once with a
  traceback while another connection held the write lock, because SQLite does not apply the
  busy timeout to the switch to WAL; the store now retries that switch within the busy
  timeout and, past it, the open is refused with one `refused (503)` line and exit 1, the
  file as it was and every connection the open made closed. Every write the store makes
  refuses the same way, 503 with nothing written (`StoreBusy`, or `LedgerError` for a checked
  ledger entry). LIMITS.md also says a folder a file-sync client keeps
  is not supported, beside the network file system it already ruled out. No response,
  record, pack or hash changes: the SYN-04 evidence sample keeps
  `3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf`, the seeded journal
  head stays `c7726f26f1d1fddd45c679b1207d1eb0cebdf9c14b682f06c28d2d48d4384991`, and every
  GET on a clean store is byte for byte what it was with the clock masked.
- Two processes writing to one store file are checked one after the other (closes #65): the
  store's write lock held only within its own process, so a `uasw record` beside a running
  service, or two `uasw` commands at once, both checked an entry against the records as they
  were before either wrote, and two corrections of one entry were both recorded (20 of 20
  rounds on Windows, 18 of 20 without a widened check). On a store file `Store.writing()` now
  also opens SQLite's write transaction (`BEGIN IMMEDIATE`) before the check, the write
  commits it and a refusal rolls it back, so the second writer waits for the first and is
  checked with it in the records: one recorded and one `refused (409)` in 200 of 200 rounds of
  two `uasw record` processes on Python 3.12 and 3.14 (`tests/test_cross_process_writes.py`).
  An entry that waits past the 5 s busy timeout is refused with 503 before anything is checked
  or written, through `POST /entries` and `uasw record` alike, where it raised the database
  error; opening a journaled store takes no write lock, so a command starts while the service
  writes; a write checked inside an open snapshot is refused, since it would read an older
  state. Reads take neither lock. No response, record, pack or hash changes: the SYN-04
  evidence sample keeps `3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf`,
  the seeded journal head stays
  `c7726f26f1d1fddd45c679b1207d1eb0cebdf9c14b682f06c28d2d48d4384991`, and every GET on a clean
  store is byte for byte what it was with the clock masked. An ingest that waited past the busy
  timeout still answered 500 after this change; the item above made it a 503.
- The concurrent-reads test opens one kept-alive connection per reader and one for its writer
  instead of a socket per request (1,696 for eight readers), counts the sockets it opens and
  fails over readers + 3, plus one for each connection the service closed as idle (at most one
  per reader), so a suite run can no longer run out of local ports on a machine that
  keeps a closed port reserved for a while; the live-service fixtures wait for the service on a
  wall-clock deadline of 120 s instead of a count of polls (issue #62). Test code only: no
  response, record, pack or hash changes.
- A draft records summary for the whole fleet, `uasw fleet-records --out fleet-records.html
  [--json]`, `GET /fleet/records` and `/fleet/records.html`, and `records/fleet.html` in the
  static demo (linked from the page beside the SYN-04 sample): the same title as the
  per-aircraft summary, one row per aircraft carrying the three statuses and the span word
  that aircraft's own summary gives (each row is `build_records` reduced, not a second
  implementation), fleet-level counts by point and status and by span, one write journal head
  and verify result for the whole store, "unchanged since head H" on a pass and the break
  otherwise, and whether every stored record reads, with the first that does not named. A
  stored entry the store cannot read leaves maintenance activities and the span not known on
  every row (liveness is decided over the whole ledger, the board's rule), a flight record
  that cannot be read leaves only its aircraft's operations and span not known, and the counts
  count each such row as not known and in no other bucket; the summary is still written, where
  the board answers 503, because that a record cannot be read is part of the report. One
  state of the store per summary: every read the per-aircraft summary, the fleet summary and
  the draft evidence pack for OSO #03 make, the projection and the journal result they show
  included, runs inside one `Store.snapshot()`, a read transaction on the request thread's own
  connection labelled with the state it reads and holding no write lock, so a write landing
  mid-build lands at once and is in the next summary, never in half of this one (before, a
  correction committed between the entries and the projection of one summary gave the entries
  of the state before it with the superseded count and the journal length of the state after
  it; `tests/test_snapshot.py`). The kept journal result, what `/health` holds and the
  projection are each labelled with the state they describe and used only by a snapshot of
  that state; a call still walks nothing, a write through the store still walks nothing, and
  a commit from outside still costs the first snapshot after it one walk, now on the reading
  thread, so no write waits for it. Twenty fleet requests with no token, zero walks; one
  outside commit, one walk for the next build, not one per aircraft; and one build reads the
  ledger once and folds it once per date, not once per aircraft. No response, record,
  pack or hash changes: the SYN-04 evidence sample keeps
  `3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf`, the seeded journal head
  stays `c7726f26f1d1fddd45c679b1207d1eb0cebdf9c14b682f06c28d2d48d4384991`, and every other
  clean-store response is byte for byte what it was with the clock masked; `fleet.json` gains
  `fleet_records`, the page its link, the OpenAPI document the two routes and `/metrics` their
  counters. Supersedes PR #59, whose summary took its snapshot on the writing connection under
  the write lock.
- Threads no longer read through one SQLite connection: a GET served beside another could
  answer 200 with the other query's rows, 404 for an aircraft that is in the store, 500, or 503
  naming a record that reads, because Python's `sqlite3` keeps one statement cache per
  connection and two threads stepped the same prepared statement (closes #60; v0.5.2 is
  affected). The writing connection is used under the write lock only; every thread that reads
  opens a reading connection of its own on its first read and each read runs inside one read
  transaction on it, closed with the store by `Store.close`; the kept journal result, what
  `/health` holds and the projection are each labelled with the state they were computed from
  (the records-summary item above says how). `tests/test_concurrent_reads.py` runs 2, 4 and 8
  reader threads through `uasw serve` in a process of its own with a writer posting meanwhile
  and compares every body with the single-threaded answer: on the version before, 23 to 39 of
  400 requests were wrong with 2 readers and 205 to 328 of 1,600 with 8; now 0 of 2,800. No
  response, record, pack or hash changes: the SYN-04 evidence sample keeps
  `3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf`, the seeded journal head
  stays `c7726f26f1d1fddd45c679b1207d1eb0cebdf9c14b682f06c28d2d48d4384991`, and a static export
  of a clean store is byte-identical to the one before with the clock masked. LIMITS.md says
  what one read promises and what a response built from several does not, and that a
  checkpoint by another connection (every `uasw` command's close) is met like a commit. Two
  entries appended at once through one store are now checked as if appended one after the
  other: `ledger.append` checked an entry against the records and wrote it without holding the
  write lock in between, so two corrections of one entry posted together were both accepted
  (through `uasw serve` on Windows, 60 of 60 pairs with reads on their own connections, 45 of
  60 on the version before); now one is and the other is refused with 409
  (`tests/test_concurrent_writes.py`).
  The description of `GET /journal/verify` in `/openapi.json` now names the connection the
  walk runs on; no other response changes.
- The store file is in SQLite's WAL mode, and `uasw verify` and `GET /journal/verify` walk the
  journal on the calling thread's own reading connection inside one read transaction, so a write issued during the
  walk lands at once (1.9 ms into a 100,000-link walk where it waited 3.86 s) and a reader on
  another connection no longer makes the store's commit fail with the database locked (closes
  #44). `PRAGMA synchronous` stays FULL and a second writer waits up to 5 s for the lock
  (`PRAGMA busy_timeout`). While a store is open, `fleet.sqlite-wal` and `fleet.sqlite-shm`
  sit beside the file; closing the last connection folds them into the file and removes them,
  so a closed store is one file; a terminated process leaves both, and the next store to open the
  file folds them in. The walk behind the records summary's journal head reads its version and
  every row in one read transaction, so another connection's commit landing halfway through no
  longer shows a break no state of the file had. README says how to copy a running store, and
  LIMITS.md what WAL changes and what it does not. No response, record or hash changes.
- A draft records summary per aircraft, `uasw records KEY --out records.html [--json]`,
  `GET /aircraft/{key}/records` and `/records.html`, and one sample for SYN-04 in the static
  demo (`records/SYN-04.html`, linked from the page): titled "Draft records summary for the
  operator's own review", it sets what the workbench holds against the record-keeping points
  of UAS.SPEC.050(1)(g) of Regulation (EU) 2019/947 as amended by (EU) 2020/639, paraphrased
  and cited: training records, maintenance activities, and operations with unusual
  occurrences, each with one of four statuses: supported by these records, partly, not
  evidenced by this workbench, or not known; the span of the records held against the 3-year
  minimum as covered, not yet 3 years, or not known (3 calendar years back from the
  computation date, to the earliest dated entry or log); and the write journal's head with
  its verify result, "unchanged since head H" when the chain verifies and "journal broken at
  link k" otherwise. A record the store cannot read leaves what depended on it not known,
  with the record named. The summary needs no token, so it never walks the journal on a call:
  the store keeps the last walk (`Store.journal_state()`, walked at startup and after another
  connection commits to the file, moved on by the store's own writes with no row read once
  their commit has gone through); `GET /journal/verify` stays guarded, and it and `uasw verify`
  walk on demand. No response, record
  or hash changes: the SYN-04 evidence sample keeps
  `3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf` and the seeded journal
  head stays `c7726f26f1d1fddd45c679b1207d1eb0cebdf9c14b682f06c28d2d48d4384991`; `fleet.json`
  gains `sample_records` and the OpenAPI document the two routes.
- `uasw ask` ends with one `refused` line on stderr and exit 1, never a traceback, when the
  service does not answer or the model backend fails (issue #49). A service that is not
  running, a host that does not resolve, a connection that times out, is reset or carries no
  HTTP reply is `refused (unreachable): the service at <url> did not answer: <reason>`, with
  no status since none was received (a 503 is the service's own answer for a record it cannot
  read); a backend
  that answers an error status is `refused (502): the model backend at <host> answered <status>
  <reason>`, with the backend's own `error` sentence when its reply carries one, a backend that
  does not answer is the same line with `did not answer: <reason>`, and a model that is not
  pulled is `refused (502): model '<tag>' is not pulled; the backend has [...]` (it was a bare
  `LookupError`). A URL or host is shown without its userinfo, query or fragment, and a
  reason that repeats them is scrubbed, so no credential reaches the line. The library raises `ServiceUnreachable` and `BackendError`, both
  `RefusedCall`, now in `assistant/errors.py` and re-exported where they were; a refusal a
  tool call raises keeps its type with the tool and path filled in. What is caught is exactly
  `urllib.error.URLError`, `TimeoutError`, `ConnectionError` and `http.client.HTTPException`
  from the exchange itself, nothing wider: the model is never given a failed or partial reply,
  nothing is printed on stdout, `--record` writes nothing, and the existing 503 and 404 lines,
  a successful `uasw ask`, every response, record, pack and hash are unchanged.
- The repository hygiene guard's reserved-word and product-name checks screen a plural as
  its singular: each split word, and the second word of each adjacent pair, is compared
  with a trailing s removed as well as as written, so a plural identifier or a plural in
  prose is reported like the word itself; a run of capitals ending in a plural s is kept as
  one word, so the bullet's two-word term is caught in the plural as it is written. The two
  checks are functions over a directory and a list of names, and the suite plants each
  reserved word and term, read at run time from the README's scope bullet so no test spells
  one and failing unless they account for every reserved digest, in the singular and the
  plural, in snake_case, camelCase, alone and hyphenated, and the bullet under its own file
  name and under another, so the allow-list is shown keyed by path and exact text. Nothing
  in the tree is newly reported; no response, record, pack or hash changes (issue #53).
- The repository hygiene guard screens every tracked file, binary fixtures as their printable
  strings and source identifiers split into words, for the words the README's scope bullet
  reserves, held as hashes like the product names; only that bullet and the upstream field
  and parameter names inside the pinned PX4 excerpt are allowed, each by its own text, never
  by file. The one local name that used a reserved word, in the JSON log formatter and the
  two synthetic-log test builders, is renamed; no response, record, pack or hash changes
  (issue #51).
- The JSON log handler writes to whatever `sys.stderr` is when a record is emitted, not to
  the stream it was when `configure_logging` was first called; `uasw` closes the store a
  command opened when the command ends, and the assistant closes the `HTTPError` it converts
  into a refusal (issue #48). The test suite treats a resource left open as an error, as
  Python 3.13+ warns for an unclosed SQLite connection, and its helpers close what they
  open; since `tests/conftest.py` closes every test's stores, `test_cli_closes_its_store.py`
  checks on any Python that each store a command opened is closed when `main()` returns,
  before that teardown; the suite is green in any module order, and CI runs it on Python 3.12
  and 3.14.
- Every ledger entry and flight record is linked into a write journal in the transaction that
  writes it (`service/journal.py`, hashlib only): a sequence number, a SHA-256 over the row's
  canonical content, the previous link's hash and the link's own hash, one chain for both
  tables. `uasw verify [--head H]` and `GET /journal/verify?head=H` (guarded as the writes
  are, token or loopback, because it reads every row on every call, the costliest read the
  service has: 2.4 s for 100,000 links, in `LIMITS.md`) walk it from the first link and report the head,
  the length and, on a break, the first bad sequence number and its kind (`sequence`,
  `duplicate`, `previous_hash`, `missing_row`, `content`, `link_hash`, `unjournaled`); so an
  entry edited, a flight deleted, a link inserted mid-chain or a row inserted with no link,
  each done directly in the SQLite file, is reported, and so is a note put on an entry or
  flight link, which no hash covers. Whatever the file holds, verifying reports and never
  raises: a record that cannot be parsed or hashed and a note that is not the migration note
  are each a `content` break at the link, never a traceback or a 500. A truncated tail
  and a chain recomputed from the file verify alone and fail only against an earlier head given
  back, and an append made in the file with its link computed as the store would is not told
  from one made through the store; `LIMITS.md` says so. A store written by 0.5.x is journaled
  when first opened, after a link holding the note that what came before it is not
  tamper-evident. A fresh seeded store verifies with one pinned head. Every existing response,
  every stored record and the evidence pack's hash are byte for byte what they were; the result
  line says unchanged since a head, never that the records are correct.
- A stored record the store cannot read (issue #43: an entry nested 100,000 deep, a record
  that is not JSON, a field missing or of the wrong type, a time with no UTC offset, each
  edited directly in the SQLite file) no longer stops the service at startup or turns every
  ledger read into a 500, and is never skipped either. Every record is read through one path
  in `service/store.py`, which raises `UnreadableRecord` naming the table, the row, the
  aircraft or component and why; the projection raises the same for an entry whose details
  cannot be used. The service starts and logs the record once as a warning; the aircraft it
  leaves unknown count as `unknown` and a gauge it leaves uncomputable is NaN, never 0;
  `GET /health` answers `degraded` with the record named under `unreadable`, from what the
  store read at startup or after another connection last changed the file, never by reading
  every record on a call (4.1 ms with 128,718 entries, in `LIMITS.md`);
  every read that depends on the record answers 503 with the same sentence, as does a write
  judged against the projection, with nothing written; `uasw` prints `refused (503): ...` and
  exits 1; and the evidence pack is still written, since a damaged store is where a pack that
  names the damage matters, with every value that depended on the record as `{"unknown": ...}`, every
  item it would have supported `not evidenced` for that reason, and the label saying so. The
  whole-ledger projection cache is keyed on SQLite's `data_version`, so an edit committed by
  another connection while the service runs is met on the next read, not hidden by a copy
  made before it. `uasw verify` keeps reporting the row as a `content` break at its link.
  Every response on a readable store, the OpenAPI document, the seeded journal head and the
  pack hash are byte for byte what they were.
- `uasw ask` no longer ends in a traceback when the service refuses a tool call (issue #46).
  A read the model asked for that answers an error status, a 503 naming a stored record the
  store cannot read, or a 404 for an aircraft key the model made up, ends the run: the model
  is not asked again, so it never holds the refusal as a tool result it could phrase as a
  value or ground an answer on, and no answer, grounding check or recording carries the
  call. `uasw ask` prints `refused (503): <the service's own sentence>` (or the status it
  answered) and exits 1, as every other command does; 401, 403, 422 and a reply with no usable
  body take the same line, with the status line's reason when the body holds no `detail`.
  `ask()` raises `RefusedCall` with the status, the sentence, the tool and the path, and
  `service_caller()` is the caller `uasw ask` builds. An unknown tool or a bad argument is
  still shown to the model, since that is its own mistake to correct. No response, record,
  recording or hash changes.

## 0.5.2

What changed in behaviour is the cost of one refusal. A `.bin` that holds no DataFlash format
definition is refused before pymavlink opens it, so a file that is not a log writes nothing to
standard error whatever its size, where 0.5.1 let pymavlink print one line per byte. The
refusal, what is stored (nothing) and the record of every readable log are unchanged. The rest
is a test that keeps this file's quoted examples checked after a release.

- `POST /ingest` and `uasw ingest` refuse a `.bin` that holds no plausible DataFlash format
  definition before pymavlink opens it, so a file that is not a log writes nothing to stderr
  whatever its size, where 0.5.1 let pymavlink's indexer print one `bad header` line per byte
  (13 for 16 bytes, 16.7 million for 16 MiB); the 422, its wording, what is stored (nothing)
  and the record of every readable log are unchanged, and `LIMITS.md` has the measurements and
  what still prints.
- `tests/test_cue_examples.py` checks the cues quoted in the newest released section of this
  file as well as in Unreleased, so a release no longer takes its examples out of the check, as
  0.5.1 took its three. The newest released section's cue count is pinned, so the next release
  fails the test until its count is written down, 0 included; an older section stays history. A
  checked section that must quote an old cue whole names it in the test's `HISTORICAL`, which
  holds it to being quoted there and stale.

## 0.5.1

What changed in behaviour is ingest. A `.bin` that is not a DataFlash log, and a `.bin` or
`.ulg` that holds definitions but no recorded data, were stored as a 0.0 s flight; they are now
refused with 422 and nothing is stored. A ULog that fails to parse and an empty `.bin` were
already refused, but left their file open; they no longer do. `uasw ingest` now refuses as the
API does and reads past a refused file, where it stopped with a traceback at the first one (or,
for an unsupported file type, exited 0). The records of every readable log are unchanged. The
rest is repository tooling, test dependencies and corrected documentation examples.

- `.claude/settings.json` and `.claude/hooks/cloud-guard.js`, for Claude Code cloud sessions on
  this repository. Before every shell command and file edit, a hook loads the guard only when
  `CLAUDE_CODE_REMOTE` is `true`, which Claude Code sets in cloud sessions and never locally.
  In a cloud session the guard refuses merges, releases, tag creation and tag pushes, pushes to
  main, forced and deleting pushes, writes through `gh api`, docker, ollama, and edits under
  `.claude/`; it allows the rest, including pushing the session's own branch. In a local
  session it refuses nothing, and no permission rule is set, because one would bind local
  sessions too. It reads command text, so it is a convenience in front of the server-side
  rules (the branch rule on main and the `v*` tag rulesets), not a wall.
  `tests/test_cloud_guard.py` pins what it refuses and allows, both ways.
- `.github/CODEOWNERS` names the repository owner for every path. With the main ruleset that
  needs one code owner's approving review, an approval from an app never counts toward a merge;
  the owner merges through the ruleset's admin bypass (`gh pr merge --admin`), which exempts
  the review only, never the three checks.
- The `life/cue.py` docstring's example of a grounded-flight cue now uses the hand-built test
  aircraft (`flown unserviceable 2026-03-11 10:00`), since the 0.5.0 demo fleet holds no such
  flight; it used a flight of the 0.4.0 seed.
- Two more cue examples now show what the 0.5.0 demo gives: the README's past-limit example is
  `BAT-04B past calendar limit 2026-08-31`, where it showed BAT-04A one cycle past, which 0.5.0
  never reaches; the `life/cue.py` grammar table shows `not known: time in service` where it
  showed a deferred defect, which no record holds.
- The `dev` extra installs `httpx2` instead of `httpx`, and asks for Starlette 1.3 or later, the
  first release whose test client runs on `httpx2`. With plain `httpx` that test client raised a
  deprecation warning on every test run. `tests/test_test_client.py` fails if it comes back.
- `read_ulog` opens the log itself and hands pyulog the handle, so a log that fails to parse no
  longer leaves its file open on the ingest path; `tests/test_flight_px4.py` fails if it does.
- A `.bin` upload with no DataFlash message at all is refused with 422 and nothing is stored,
  as a junk `.ulg` already was; an empty `.bin` no longer leaves its file open.
- A `.bin` or `.ulg` with definitions, metadata or parameters but no recorded data message is
  refused with 422 and nothing is stored, where it was a 0.0 s flight; one data message of any
  type, read by the tool or not, still makes a flight, and every fixture's record is unchanged.
- `uasw ingest` no longer stops with a traceback at a log it cannot read: it prints one
  `refused (422)` line naming the file, with the reason `POST /ingest` gives, stores nothing for
  it, reads the files after it, and exits 1 once all are read if any was refused.
- `uasw ingest` refuses a file whose type it has no reader for in the same way, with the
  `unsupported file type` text `POST /ingest` gives, and counts it toward exit status 1; it
  logged a line and exited 0.

## 0.5.0

One rule, stated once and applied everywhere: **a limit counted in completed units is reached
when its last unit completes.** A cycle completes when its flight is over, an hour when it
has been flown, a calendar day at midnight. Three changes to the rules follow from it; then
the tool reports a flight logged while the records show the aircraft grounded; then the
synthetic fleet is generated so that its aircraft do not make such flights. The order
matters and is kept below: the first two were measured on the 0.4.0 seed, unchanged, and
the third changes that seed. The version string became 0.5.0 with the release.

**What the released 0.4.0 seed recorded, stated plainly.** One take-off on a battery pack
already at its life limit, which 0.4.0's own board called serviceable (SYN-01, 2026-08-06
11:07:54, BAT-04A at 300 of 300 cycles), and six flights by aircraft that 0.4.0's own board
showed as unserviceable or in maintenance: SYN-01 at 12:09:19 that day and on 2026-08-08 at
12:24:12, one and two cycles past the limit; SYN-05 on 2026-08-07 at 08:41:42, on 2026-08-08
at 08:54:49 and on 2026-08-10 at 09:18:30 and 10:02:32, with a work order open that said to
inspect before the next flight. The pack was then recorded as "placed in storage" at 303
cycles. None of it was a real aircraft or a real flight; all of it was the demo teaching
what no operator should do, and none of it was flagged. The v0.4.0 tag and its release are
not moved or edited.

### Changed: a life limit reached grounds the aircraft

Until now a fitted part with nothing left of its cycles or hours read "due soon" and the
board read serviceable: "has 0 cycles left of its 300-cycle life limit". The ledger has
refused to fit a part in exactly that condition since 0.3.0 (14 CFR 43.10(c), "after it has
reached its life limit"), so the two rules disagreed at the limit: a part the ledger would
not put on an aircraft could take off on one. Now a part whose cycles or hours have reached
its limit, exactly or past it, is `overdue` and the aircraft is unserviceable. Before an
aircraft's first log, a limit reached grounds it as a limit past already did.

New sentences, one per basis, for remaining exactly 0:

- "battery pack BAT-04A on aircraft SYN-01 has reached its 300-cycle life limit"
- "propeller set PROP-01 on aircraft SYN-01 has reached its 300 h life limit"

Sentences that can no longer be produced: "... has 0 cycles left of its 300-cycle life
limit" and "... has 0.0 h left of its 300 h life limit". Every other sentence of the engine
is word for word what it was, including the calendar ones.

The calendar rule was checked against the same reasoning and stays: a calendar life of N
calendar months runs through the last day of its month (14 CFR 91.409(a) counts calendar
months to their last day), so on that day part of the last unit is left and the part is
within its life; it is past from the next day. "0 days left, due by <date>" is therefore
still a valid part, where "0 cycles left" was not.

Not changed: an inspection at exactly zero hours remaining still reads "due in 0.0 h". The
100-hour inspection has a tolerance for the flight that overruns it (91.409(b)); a life
limit has none. LIMITS.md says so.

### Changed: a flight's cycle and hours count once the flight is over

Until now a log counted from its UTC start, so a cycle was counted as the aircraft took
off, and with the change above the board would have grounded an aircraft at the start of
its last permitted flight. A record holds no landing time (flight time is a total airborne
within the log, and the UTC start is the log's start), so a log now counts from its end,
start plus span: the last instant its flight can have ended. `life.engine.log_end` and
`life.engine.counted` are that rule, and everything that asks "by this date" uses it: the due
list, time in service, a component's usage when the ledger judges an install or derives an
inspection's hours, and the logs a dated board row, reconciliation or evidence pack lists
(`flights_until`). At a date inside a log, that log is not listed and not counted; before
0.5.0 it was both.

A flight with no recorded end: a log with a UTC start always has an end, even when its
flight time is not known (one cycle, no hours, from that end); a log with no UTC start counts
for the airframe at any date and for no component, as before; flight no log covers counts
from the end of the log it followed, the earliest it can have been flown, so a limit is never
reported later than it was reached (LIMITS.md).

### Changed: a part may be fitted on the last day of its calendar life

0.3.0 refused an install on the last day of a part's calendar life with "its
24-calendar-month life limit ends that same day, <date>", while the board called a fitted
part valid on that same day. By the rule above the life is reached when that day ends, so
the refusal is withdrawn and that sentence no longer exists. From the next day the install
is refused as before, with the unchanged sentence "its 24-calendar-month life limit ended on
<date>". This is the only 409 whose rule or words changed; no 422 changed. The board and
the fit refusal now agree at the limit on hours, cycles and calendar, and
`tests/test_reached_limit_and_landed_usage.py` holds that through the ledger on each basis.

### Added: the cue of a reached limit

"BAT-04A reached 300-cycle limit", "PROP-01 reached 300 h limit"; with an id too long for
that form, "<id> reached 300 cycles" and "<id> reached 300 h". The checker refuses "reached"
on a cue whose sentence does not say "has reached", and any other word on a cue whose
sentence does: a part one cycle past is not merely at its limit, and one at its limit is
neither "left" nor "past". The demo page's two captions say "reached or past" and "at or
past" where they said "past".

### Measured on the 0.4.0 seed, unchanged: 0.4.0 against the changes above

Same seed, same records, 1018 answers compared: the four dated routes with and without cues
for all nine aircraft at the 24 scene plan times and at now, plus flights and reconciliation.

- **58 answers differ, at 8 of the 24 plan times; none at 2026-10-01 and none at now.** Six
  of the eight are the first second of an aircraft's first log (SYN-01, 02, 03, 04, 05, 07)
  and one, 2026-08-06 11:08, is inside SYN-01's third log: that log is no longer listed or
  counted, so the row's `flights` and `flight_time_known_s` are lower and each hours and
  cycles item reads one flight less. The eighth is 11:07 that day, below.
- **One board state differs at a plan time:** SYN-01 at 2026-08-06 11:07 reads unserviceable
  ("has reached its 300-cycle life limit") where it read serviceable. At 11:08 it is
  unserviceable in both, with the reached sentence where it had "1 cycle past". SYN-03 at
  2026-08-11 09:00 keeps its state and reads 1.1 h overdue where it read 1.7 h.
- **Over the whole period**, SYN-01 turns unserviceable at 2026-08-06 09:07:54, when its
  second log ends with BAT-04A at 300 of 300, not at 11:07:54 when its third log starts; each
  later count moves from a log's start to its end. No other aircraft's state changes at any
  instant; SYN-03's overflown hours step at log ends.
- **The nine recorded assistant runs replay identically**, records and text, and stay
  grounded: none was recorded again and no model was run.
- **No ledger hash changes** in any of 225 evidence packs (nine aircraft, 25 dates); the
  published SYN-04 sample keeps
  `3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf`. Eight packs differ in
  their computed sections, all at the dates above.

### Added: a flight logged while the records show the aircraft grounded is reported

A log is evidence: it is never refused, and its flight counts toward usage whatever the
board said. Until now nothing compared the two. `life/grounded.py` compares every log's
start with the board state the records give at that instant, and a flight that began while
that state was a known unserviceable, in maintenance or AOG is reported:

- "a flight of aircraft FX-01 was logged from 2026-03-11 10:00:00 UTC while the records
  show the aircraft unserviceable at that time: battery pack BAT-FX on aircraft FX-01 has
  reached its 300-cycle life limit"

One sentence per flight: the aircraft, the log's start, the state, and every cause that
grounded it at that instant, worst first, in the board's own sentences. With `?cues=true`,
`cue` ("flown unserviceable 2026-03-11 10:00", "flown in maintenance 2026-03-10 10:00",
"flown AOG 2026-03-10 12:00") and `cause_cues`, the existing cues of those causes ("BAT-FX
reached 300-cycle limit"). These examples, and the sentence above, are what the hand-built
test aircraft FX-01, FX-02 and FX-03 give (`flown_grounded()` in
`tests/test_grounded_flights.py`); the demo fleet generated since 0.5.0 holds no such
flight. The sentence says the records and the log disagree; it does not say which is
right, and LIMITS.md lists what it cannot know: an entry dated back, a time typed to the
day, a log filed under the wrong airframe, a check flight the operator permitted.

What is judged. The instant is the log's start itself, on everything dated up to and
including it, the log's own flight excluded (a log counts from its end): the answer the
board gives at `as_of=<the log's start>`, so every finding can be checked there. A log
that starts the second before a work order opens is not reported; one that starts at the
same instant is.

What is never a finding. A state that is not known: a flight before any maintenance record
existed, and every log of an aircraft with no record. A log with no UTC start, which cannot
be placed in time. A log with 0 s airborne, or one that cannot say whether the aircraft
flew. The second upload of the same log. Each is listed as not judged, with why, and the
answer carries how many logs were judged, so an empty list is never mistaken for a clean
one. The two public showcase aircraft are never judged, by key, whatever the store holds.

Where it is served, and why there.

- `GET /aircraft/{key}/grounded-flights` and `GET /fleet/grounded-flights`, with `as_of` and
  `cues`: the logs that had ended by then, judged, with the findings in the order the logs
  started and the logs not judged.
- The evidence pack, in its usage section, as sentences: a pack that lists an aircraft's
  flights and its maintenance log and stays silent where the two disagree would be hiding
  what a reader of it looks for first. No pack's ledger hash changes.
- The demo page, above the fleet table, with the count of logs judged and not judged.
- Not the board, the due list, a board row's `findings` count or reconciliation. The board
  is the state now with its reasons, and a past flight is neither; and those are the answers
  the nine recorded assistant runs read, which stay byte for byte.
- Not the assistant: a seventh tool would change what the model is offered, and the nine
  runs, made with six, would no longer be runs of the assistant as it stands. That waits for
  a change in which runs are recorded again.

Measured on the 0.4.0 seed, still unchanged, the changes above against this one: all 1021 existing
answers compared (the four dated routes with and without cues for nine aircraft at the 24
scene plan times and at now, plus flights, reconciliation, the fleet's findings, the ledger
and health) are identical; the nine recorded runs replay identically and none was recorded
again; no ledger hash changes in 225 evidence packs and each pack is identical apart from
the new part of its usage section; the published SYN-04 sample keeps its hash and gains
"Of the 3 logs judged, not one started while the records show the aircraft unserviceable,
in maintenance or AOG." The static site's `fleet.json` gains one key, `grounded_flights`,
and every existing key is identical. The new fleet route answers 40 logs, 32 judged, 8 not
judged, 7 findings at now; at the plan times the findings appear as their logs end: none
through 2026-08-06 11:08, two by 2026-08-07 08:27, five by 2026-08-08 13:59, seven from
2026-08-10 13:59.

### Changed: how the synthetic fleet is generated

A generation change, made so that the demo fleet no longer records flights by grounded
aircraft. With the rules above on the 0.4.0 seed, seven logged flights started while the
records showed the aircraft unserviceable or in maintenance (the six and the take-off listed
at the top of this section), and the finding reported exactly those seven. Three things
change in `fleet/synthetic.py`:

- **BAT-04A starts three cycles short of its limit, not two** (297 cycles before, where it
  had 298). SYN-01's third flight, from 2026-08-06 11:07:54, is then the pack's 300th cycle:
  a permitted flight, and its last. The aircraft is serviceable when it starts and through
  it; when its log ends at 11:39:19 the pack has reached its limit and SYN-01 is
  unserviceable, until the pack comes off on 2026-08-13 at 08:00.
- **Logs end at grounding.** Every flight is drawn as before, so every random draw is what
  it was; then each log that would start while its aircraft's own records show it
  unserviceable, in maintenance or AOG is left out, judged by the comparison the service
  reports with (`life/grounded.py`), repeated until none remains. SYN-01 keeps three logs of
  five and SYN-05 two of six; the fleet has 30 synthetic logs where it had 36. The rule is
  the generator's, not a list of logs: a different seed is filtered the same way.
- **BAT-04A's removal reads "tagged unserviceable and segregated"**, which is what is done
  with a life-expired part, where it read "placed in storage". It comes off at exactly 300
  cycles, where it came off at 303.

What does not change, pinned by digest in `tests/test_synthetic.py`: the flights of the five
other aircraft, the logs SYN-01 and SYN-05 keep, and all 60 entries but BAT-04A's
registration (its cycles) and removal (its statement), byte for byte. The entry ids are the
same, and every entry is still accepted by the ledger's write rules in order.

Recorded again: runs 02 and 07, on 2026-10-01, with qwen3:8b at the same weights (digest
`500a1f067a9f…`, checked before recording) and the same computation date. Run 02 reads the
board rows, where SYN-01's `flights` is 3 for 5 and SYN-05's 2 for 6; run 07 reads SYN-01's
entries, where the removal's statement changed. Each was run once, passed the grounding
check, and is kept as it came; no attempt failed and nothing was chosen between answers. Run
07's answer is word for word the earlier one. Run 02 names the same three aircraft with the
same causes; its closing sentence says the other aircraft "are either serviceable or have
unknown maintenance status" where it said "or have no maintenance record entered", which is
less exact and stays. The seven other runs replay unchanged and were not touched.

Measured, the 0.4.0 seed under the rules above against the new seed:

- **Findings: none**, where there were seven. 34 logs (30 synthetic, 4 real), 26 judged, 8
  not judged, where there were 40, 32 and 8.
- **Ledger hashes:** the published SYN-04 sample keeps
  `3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf`. SYN-01's changes, from
  `730f95f06daf78db0a7be7806fb1270acfcff660b72989b839857c959e9249ec` to
  `eec1794ac2b29ec2937d72ab04bae3905936524f2455483c1c7631fa6b6f231c`, at every date from the
  removal on, because that entry's statement changed. No other aircraft's changes.
- **Board states at the 24 scene plan times and at now: two differ**, both SYN-01, at
  2026-08-06 11:07 and 11:08, serviceable where the unchanged seed read unserviceable. Over
  the whole period SYN-01 turns unserviceable at 11:39:19 that day (it turned at 09:07:54),
  with "has reached its 300-cycle life limit" until the pack comes off, never "past". Every
  state at 2026-10-01 and at now is what it was.
- **Other answers:** 242 of 1021 differ. From their grounding on, SYN-01's and SYN-05's rows
  count fewer flights (3 for 5, 5534.2 s for 7516.9 s; 2 for 6, 2194.6 s for 7139.8 s) and
  their hours and cycles items read that much less; SYN-04's lent pack BAT-01B reads 272
  cycles left where it read 270, having flown two flights fewer on SYN-01.
- **The demo page at now:** 42 values of `fleet.json` differ, all of the kinds above, and
  the section of flights logged while grounded reads none of 26 logs judged where it listed
  seven of 32. The SYN-04 sample pack differs in five values, all BAT-01B's two cycles.

Tests: 314. 20 in `tests/test_reached_limit_and_landed_usage.py`, 16 of which fail
on 0.4.0; 35 in `tests/test_grounded_flights.py` and two in the browser test for the
finding: every log of the seed accounted for, each state and each not-known case on a
hand-built fixture through the ledger, the showcase exclusion, the instant judged, an upload
for a grounded aircraft accepted and counted, five mutations of the rules that each change
the answer, and a checker that refuses each altered property of a finding and of its cue.
With the seed, the test that pinned its seven findings pins none; the routes, the pack and
the page are tested on three hand-built aircraft added to the demo fleet (five findings),
and the page is rendered once with none and once with five; a test puts the left-out logs
back and finds six reported; `tests/test_life_fleet.py` holds SYN-01 serviceable through
its third flight and unserviceable from the end of that log, and SYN-05 with no log after
its work order opens. Tests that counted SYN-01's five flights count three (302 cycles for
304 in three refusal sentences, whose words are otherwise the same).
Seven existing tests in five files changed because their rule changed, each saying
so where it changed: the cue mutation test accepts a reached cue as its overdue example; the
0.3.0 refusal sentences are five, not six; the SYN-01 story test follows the unchanged seed
under the new rule; two install tests expect a fitted part at its limit to ground the
aircraft, and a third expects an install on the last calendar day to be accepted; time in
service at a first log's start is the total entered, the log's own flight counting from its
end.

Changed: `life/engine.py`, `life/cue.py`, `life/grounded.py` (new), `ledger/validate.py` (the
calendar boundary of the fit refusal), `service/app.py` (`flights_until`, the two new routes),
the usage section of the evidence pack, the static export (one new key) and the demo page
(two captions, one new section), `fleet/synthetic.py` (the generation), recorded runs 02 and
07. Not changed: the ledger's file format, the shape of every response that existed, the
seven other recorded runs, the evidence sample's hash. The release commit changes the
version string to 0.5.0 and the examples of a finding in this file and README.md, and no
code.

## 0.4.0

### Added: a short cue beside every sentence, on request

Every reason and due item is one full sentence, up to about 230 characters, because the
sentence is the record's word; a wall board cannot carry that. With `?cues=true` on
`/aircraft`, `/aircraft/{key}`, `/aircraft/{key}/due` and `/fleet/due`, each due item gains
`cue` and the board state gains `status_cue` and `status_cues`, one per reason in the same
order: at most 40 characters, built from the same fields as the sentence by one grammar in
`life/cue.py`, never typed per case. The sentence stays exactly as it is.

What a cue keeps and drops. Kept: the part id or inspection name, the number, its unit and
the direction. Dropped: the aircraft key (a board row names it), the regulation, the
tolerance explanation, a calendar item's count of days (its date stays), and a work order's
description (a person's words, never cut). A cue says what its state says and nothing
stronger or weaker: "PROP-01 102.9 h left of 300 h", "BAT-01A 206 cycles left of 300",
"BAT-04B 17 days left, due 2026-08-31", "100 h insp due in 82.5 h", "annual insp due by
2027-04-30"; past a limit, "BAT-04A 1 cycle past 300-cycle limit", "BAT-04B past calendar
limit 2026-08-31", "100 h insp 12.0 h overdue"; inside a tolerance, "100 h insp 3.6 h
overdue, in tolerance"; not known, "100 h insp: time in service not known"; open work orders,
"AOG awaiting parts since 2026-08-14", "in maintenance since 2026-08-07", "deferred defect
since 2026-08-07"; a board state's own cue is the state, or "not known: no maintenance
record" and "not known: time in service".

Proven by `tests/test_cues.py`: every cue the seeded fleet produces at every scene plan time
and at now is within the limit; every cue names the same part, numbers, unit and state as its
sentence, judged by a checker that a mutation of each property fails; every cue passes the
assistant's own grounding check against its item, so it adds no number, id, date or name the
records lack.

Why on request. Adding a field to the responses would change what four of the nine recorded
assistant runs replay and what the evidence pack holds. The plain response models now forbid
extra fields, so a response is one shape or the other; without the option the bytes are
exactly what they were, the recordings replay unchanged, the evidence pack does not carry
cues, and the assistant does not read them.

Changed: `life/cue.py` (new); the `cues` option on the four routes and the cued response
models (`cue`, `status_cue`, `status_cues`); the plain response models forbid extra fields;
the version string. Not changed: the ledger and its file format, every response without the
option, the seed, the nine recorded runs, the published evidence sample's hash.

### Documentation: corrections to the 0.3.0 text, made after the v0.3.0 tag

Three sentences about 0.3.0 were wrong in wording, not in behaviour, and are corrected in
this file and in README.md. The files inside the v0.3.0 tag and the v0.3.0 release notes keep
the earlier wording; the corrected text below is what the documentation has said since
2026-09-29, and no code, test, recording or version changed with the correction. It is
listed under 0.4.0 because 0.4.0 is the first release whose files carry it: the v0.3.0 tag
is not moved, and no 0.3.1 was cut for wording alone.

- The 0.3.0 heading "Refused: fitting a part that is past a life limit" now reads "Refused:
  fitting a part that has reached a life limit". The rule under it always refused a part
  exactly at its limit too.
- The 0.3.0 section said every re-recorded answer "passed the grounding check on its first
  recording". It now also says that the first attempt at four of the five runs failed with
  a server error while the model was loading and produced no answer, so each was run once
  more, and nothing was chosen between answers.
- README.md said the first five recorded runs were "recorded once with `--record`". Two of
  them, and three of the four that follow, were recorded again in 0.3.0; README now says so.

Found in the same sweep and corrected: README.md described the ledger refusing a part
"after reaching or exceeding" a limit, next to a citation of 14 CFR 43.10(c), whose words
are "reached its life limit"; its list of what remains said the ledger refuses to fit a part
"past a limit", where it refuses one that has reached a limit; and its list of board states
left out "not known", which 0.3.0 added.

## 0.3.0

### Corrected: time in service before an aircraft's first log is not known

The hours before the first log are entered as one total: the time in service the aircraft
had reached by the first log this tool holds. Until now the engine used that total at any
earlier date too, so a query about a date before the first log printed a time in service
no record supports. Reproduced before the change on the seeded fleet: SYN-03, whose 110.0 h
before its first log of 2026-08-11 were entered on 2026-06-04, read 110.0 h on 2026-07-01,
and its 100-hour inspection read "10.0 h overdue, within the 10 h tolerance", a state that
reads as leave to fly, on a date the tool knows nothing about. Every synthetic aircraft read
"serviceable" at dates before its first log for the same reason.

The rule now: before an aircraft's first dated log, when hours before it were entered, the
time in service is not known. The inspection items that depend on it are in a state of their
own, `unknown`, with `used` and `remaining` not known and a sentence that says why. The board
is not known with that reason, unless an open work order or a life limit already past
grounds the aircraft: AOG, in maintenance and unserviceable win, and the sentence stays
among the reasons. Serviceable and serviceable with deferred defects are never asserted on
a time in service the records cannot give. With no hours entered the time is known to be
zero; with no dated log at all the total stands; a query at now is never before the first
log. The evidence pack, the board list, the due routes and the fleet due list carry the
state; `/fleet/due` sorts `unknown` after `overdue` and before the tolerance states.

Writes: an inspection whose hours the tool would derive at such a date is refused with 422
("at_hours_s cannot be derived: ...; state at_hours_s"), because the derived value would be
the invented one; stated hours are accepted, and are not checked against a time in service
that is not known.

### Corrected: an annual inspection counts toward the 100-hour rule

14 CFR 91.409(b) asks for "an annual or 100-hour inspection" within the preceding 100 hours
of time in service. The engine counted only the 100-hour inspection. Now the later of the two
starts the 100-hour interval. `fleet.toml` says so with `satisfied_by = ["annual inspection"]`
on the 100-hour rule, and the note for an aircraft with neither recorded names both. In the
seeded fleet every annual is older than the 100-hour inspection that follows it, so no
seeded state changes.

### Refused: fitting a part that has reached a life limit

A component that has reached any of its life limits on the day it is fitted, exactly or
past it, in hours, cycles or calendar months as `fleet.toml` sets them for its kind, cannot
be installed. The write is refused with 409 and one sentence that names each limit:
"BAT-04A cannot be fitted to SYN-04 at 2026-08-13 08:00 UTC: it has flown 303 cycles, past
its 300-cycle life limit; a life-limited part that has reached its life limit is replaced,
not fitted again". A limit is reached when nothing of it remains: "it has flown
300 cycles, the whole of its 300-cycle life limit", "it has flown 300.0 h, the whole of its
300 h life limit", "its 24-calendar-month life limit ends that same day, 2026-08-31". The
usage is what the records held by the install's date, on every airframe the part had been
fitted to, counted as the due list counts it (14 CFR 43.10). Reproduced before the change:
the seeded fleet itself refitted BAT-04A to SYN-04 at 303 cycles and fitted BAT-04B five
months after its calendar life had ended, and the ledger accepted both, as it would have
from any operator.

The ruling on the boundary: 14 CFR 43.10(c) requires a control method that deters "the
installation of the part after it has reached its life limit" (text checked against the
2025 edition on govinfo), so a part with nothing left is refused, not only a part past its
limit; the refusal sentence uses the regulation's words. The board's boundary is another
question, whether a part already fitted may keep flying: there remaining 0 is due soon, not
overdue, and a part fitted one cycle short flies its first cycle as due soon and is past
its limit on the next. A first draft of this change accepted the at-limit install on the
board's boundary; the regulation's words overrule it, and no release carried that draft.

The rule is judged at the entry's own date like every other rule of the write path. So a
back-dated install is accepted when the part was under its limits on that date, although it
may be past one today: the normal life of a part is to cross its limit while fitted, and
there the board reports it, the install stands, and taking the part off is allowed, as is
registering a part past its limit. The re-check of later entries carries the rule: a write
that would leave an already recorded later install over its limit is refused naming that
install. One sentence is amended: a pack one cycle past its limit reads "1 cycle past", not
"1 cycles past".

### Changed: how the synthetic fleet is generated

The seed told a story the ledger now refuses to record, so the story changes; every seeded
entry must be one the write rules accept in order, and a test holds that. BAT-04A still
begins on SYN-01 two cycles short of its limit and crosses it on SYN-01's third flight, on
2026-08-06 between 11:07 and 11:08 UTC; it comes off SYN-01 on 2026-08-13 at 08:00 UTC into
storage, stays registered, and is never fitted again. SYN-01 lends BAT-01B to SYN-04 at that
hour; its cycles from SYN-01 count on SYN-04 and stay under the limit, so the seed still
shows life status travelling between airframes. BAT-04B is in service since 2024-08-15, so
its 24-calendar-month life ends on 2026-08-31 while it is fitted, and SYN-04 is grounded from
2026-09-01 00:00 UTC by that pack alone. No pack crosses its cycle limit on SYN-04.

The hours stated at the annual inspection were 0.0 on every aircraft, next to a later
100-hour inspection stating tens of hours. Now the record before the first log describes one
steady rate of flying, from the 100-hour inspection to the total reached by the first log
and back from there, down to zero: four aircraft state hours at their annual, and SYN-03 and
SYN-05 still state 0.0, where that rate runs out before the annual's date. The hours before
the first log stay dated the day before the earliest inspection, months before the first
log: an inspection that states hours is accepted only once those hours are on record at an
earlier date, so the seed has no later date open to it, and the not-known window of the
previous section is as small as an honest record of this fleet allows (LIMITS.md). The
random draws are unchanged, so every other seeded number is the same as in 0.2.0.

What changes, measured at the scene plan's times: on 2026-08-03 six synthetic aircraft that
read "serviceable" or "serviceable with deferred defects" read not known, each before its
first log; on 2026-08-06 10:00 four do, SYN-01 and SYN-05 having flown by then; SYN-04 reads
not known on 2026-08-13 00:00 (it read unserviceable, by a pack whose life had ended before
it was fitted), serviceable on 2026-08-14 and 2026-08-20 (it read unserviceable), and from
2026-09-01 unserviceable by BAT-04B alone. Every other state at every listed time, and every
state at 2026-10-01, is the same. The published evidence sample for SYN-04 changes with its
records: its ledger hash was `157e5edb68a7c46496967bc798c5330cb87510a97d778fa2f0e7140998f78634`
and is `3515dcb1fc7f1282c73fad1c6fbc9ebe39df61537c5629145a4b55d96f42eabf`.

### Re-recorded: five assistant runs, after the seed change

Five of the nine recorded assistant runs no longer replayed on the changed seed: the two
about SYN-04's due items and the fleet's states (its reasons changed), and the three that
list ledger entries of SYN-01, SYN-04 and SYN-05 (SYN-01's two new entries shift every
later id by one, and the annual hours changed). No recording was edited. Each of the five
was recorded again on 2026-09-28 with the same model and the same weights (qwen3:8b, digest
`500a1f067a9f…`), against this seed, at the same computation date, 2026-10-01. The first
attempt at four of the five failed with a server error while the model was still loading
and produced no answer; each of those four was run once more after the load. So every run
produced exactly one answer, nothing was chosen between answers, and every answer passed
the grounding check. The four other runs replay as they were.

What the answers say now, against what they said: the SYN-04 due run names BAT-04B's
calendar limit passed on 2026-08-31 and no cycle item, where it named two packs; the
not-serviceable run lists SYN-04, SYN-05 and SYN-07 with the same reasons the board gives,
and no longer names SYN-03's deferred defect, which is not "not serviceable"; the SYN-05
work order run gives the same recorder and time; the SYN-01 supersession run says entry #5
superseded entry #4 for the same reason, adding that it corrected the time in service; the
SYN-04 components run names BAT-01B fitted on 2026-08-13 in place of BAT-04A. The three
runs that use the ledger end with the sentence that the workbench does not certify
airworthiness or return to service, and the not-serviceable run now ends with it too.

Retired with the re-recording: the byte-for-byte pin of the run "Which aircraft are not
serviceable, and what stops each one?" (SHA-256 `60bade96…28e8c`), which held that run's file
from before `list_aircraft` was dated (0.2.0), with a replay allowance that supplied the
missing date. Its new recording carries the date like every other, so the allowance is
gone and the replay tests hold every recorded call to exactly the query it recorded; a test
checks that every dated call carries the computation date. The frozen-clock replay at
2028-01-01 covers all nine runs as before.

Changed: `life.engine.time_in_service` returns a value or an Unknown; `DueItem.used` and
`DueItem.remaining` may be Unknown; `DueState` gains `unknown`; `LifeRule.satisfied_by`;
`DueItemOut.used` and `.remaining` may be `{"unknown": ...}`; `life.engine.component_usage`;
`ledger.validate` judges every install against the part's life limits; the seed's entries
(60, from 59) and their ids from SYN-01's group on; five recordings; the version string.
Not changed: the ledger and its file format, every response shape, the flights, the seed
value.

## 0.2.0

### Corrected: a state at `as_of` is built from the entries that had occurred by then

In 0.1.0, a query for the state of an aircraft at a past time used every live ledger entry,
including entries dated after that time. The records the life engine reads were folded once
from the whole ledger, with no time parameter, and the time given as `as_of` only limited
which flights counted and set the calendar arithmetic. The consequences, all reproduced
before this change:

- `/aircraft/{key}/due` and `/fleet/due` at a past `as_of` reported work orders opened after
  it, with a reason that named the later date, and measured inspections done after it. In
  the seeded fleet, SYN-05 was "in maintenance" and SYN-07 "AOG" at every `as_of`, including
  January 2026, months before those work orders were opened in August.
- `/aircraft` ignored `as_of` and always answered for the moment of the request.
- The evidence pack at a past `as_of` listed every entry and flight about the aircraft,
  those dated after `as_of` included, and its ledger hash covered them. Two packs for the
  same aircraft at different dates carried the same hash.
- The assistant's `list_aircraft` tool called `/aircraft` without a date, so an answer at a
  pinned computation date drew the board from the day of the question.

Queries at now were not affected, with one narrow exception. An entry may be dated up to
five minutes ahead of the server clock, the allowance for clock skew; anything later is
refused. 0.1.0 counted such an entry at once. 0.2.0 counts it when its time arrives, so for
those few minutes a query at now no longer shows it. Apart from that window the whole
ledger and the ledger as of now are the same set.

The rule now: liveness (what a correction or retraction has killed) is decided over the whole
ledger first, as known now; then only live entries with `occurred_utc` at or before `as_of`
are folded, and only flights that had started by `as_of` count. This is valid time, not
record time: "what was true at `as_of`, as the ledger stands today". `recorded_utc` is kept
for the other question, which nothing asks yet.

Changed: `ledger.project(entries, as_of)`, `Store.projection(as_of)`, `Store.maintenance(key,
as_of)`, `Store.components(as_of)`; `GET /aircraft?as_of=` and `GET /aircraft/{key}?as_of=`;
the evidence pack's entries, flights, reconciliation, record and components are fixed at its
`as_of`; the `list_aircraft` assistant tool is dated. Not changed: the ledger, every response
shape, every pinned test at 2026-10-01, the published evidence sample (its hash is the same
before and after), and eight of the nine recorded runs.

The recorded run "Which aircraft are not serviceable, and what stops each one?"
(`02-not-serviceable.json`) was made when `list_aircraft` was undated. Its file is unchanged,
byte for byte, and its SHA-256 is pinned in the replay test; on replay the tool now sends
the run's computation date, and the recorded records equal the dated ones, so the recorded
answer stands. A new test replays every recording with the clock frozen at 2028-01-01, so
no recorded call depends on the day the tests run; without the change, run 02 would have
started failing on 2026-12-25.

### Corrected: a write is judged at the entry's own date, and may not break a later entry

Until now a new entry was judged against the ledger as of now, the same whole-ledger fold
the reads used before this release. Reproduced before the change: a state change back-dated
inside a work order's open window was refused with "was closed on" when the order had been
closed later; a close dated before a later state change was accepted, and that state change
then sat on a closed order, visible at any `as_of` after it; a remove dated inside an
installation window that a later remove already closed was accepted, and the later remove
then took the part off an aircraft it was no longer on and was silently ignored by the
fold; a retraction of a remove was accepted while a later install on another aircraft
relied on it, leaving the part on two aircraft at once; hours before the first log set
lower and back-dated before an inspection that stated more hours were accepted; and a
correction dated away from the entry it corrected was accepted, leaving a window between
the two dates in which neither counted.

The rule now: every entry is judged against the records as they stood when it happened,
the fold of the live entries that precede it, with liveness decided over the whole ledger
first as in every read; then every already recorded later entry of the same subject is
judged again with the new one in place, and the write is refused with 409 if one of them
would no longer hold, naming that entry. Nothing is written on a refusal. A correction
keeps the `occurred_utc` of the entry it corrects and takes its place among entries at the
same instant; to move a date, the entry is retracted and a new one recorded. This is valid
time throughout: when an entry was recorded plays no part in any check, and record time is
not queryable through any route or tool.

Writes that change answer:

- Accepted now, refused before: a state change dated inside a work order's open window
  when the order was closed later.
- Refused now (409, naming the entry that would no longer hold), accepted before: a close
  dated before a later state change of the same order; a remove dated inside a window that
  a later remove closes; a retraction of a remove that a later install elsewhere relies on;
  hours before the first log set lower, dated before an inspection stating more hours than
  the aircraft would then have had.
- Refused now for the right reason: a second close dated before the recorded close names
  the entry that would land on a closed order; an open-ended install into a gap before a
  later install elsewhere names that later install. Both were refused before, the first as
  "was closed on" a date after the new entry, the second as installed elsewhere later.
- Refused now (409), accepted before: a correction whose `occurred_utc` differs from the
  entry it corrects. `uasw record ... --supersedes N` without `--at` now takes entry N's
  date; the API needs it stated, and the refusal names it.

Every refusal not listed above keeps its 0.1.0 sentence word for word, and
`tests/test_ledger_refusals.py` asserts each 409 of the write path in full. During 0.2.0
development two of them were damaged and are restored before release: an install dated
before the component's registration read "it was registered on <date> registered", and a
remove of a part not fitted, or fitted elsewhere, lost the aircraft it was asked about. No
release carried either.

Changed: `ledger.validate`, `ledger.project(entries, before=)`, `ledger.project.fold_key`
(a correction sorts at its target's place; the seeded fleet folds the same), the CLI
default date of a correction. Not changed: the ledger and its file format, every response
shape, the nine recorded runs, the published evidence sample's hash. One existing test
recorded an inspection with derived hours and then set the hours before the first log
lower, dated earlier; that order is now refused, and the test enters the hours first.

## 0.1.0

First release.
