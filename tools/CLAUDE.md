# GridSync Schedule Fetcher — Claude Code Instructions

> **The schedule now updates itself.** `.github/workflows/update-calendar.yml` runs
> `tools/update_calendar.py`: daily for the whole season, every 6 hours Friday to Sunday for the
> next events. It covers F1, F2, F3, WEC, ELMS, IndyCar, NASCAR, WRC, IMSA, GTWCE, NLS, MotoGP, Moto2 and Moto3. The IMSA and
> WRC sites refuse scripts, see the order of trust below. F2 and F3 dates come from Wikipedia until
> their own sites publish the season. IMSA session times are typed into `tools/calendar_sync/imsa_sessions.json`
> from IMSA's PDFs. Supercars and BTCC are no longer offered or updated, but
> must stay in the file, empty: versions already installed require all 16 series. Do not edit the JSON of an automated series by
> hand: the next run overwrites it. Fix the reader in `tools/calendar_sync/sources.py` instead,
> and run `python -m unittest discover -s tools/tests`. `tools/calendar_state.json` holds the
> whole season between runs.
>
> Order of trust: the official site always wins, then motorsportscalendar.com, motorsport.com (not
> read: it refuses scripts), ESPN, and Wikipedia last. motorsportscalendar.com and ESPN
> (`tools/calendar_sync/others.py`) check dates and race times, and stand in only where the official
> source has no times. Two that agree with each other outvote a more trusted one, but never the
> official site. IMSA and WRC have no
> official source a script can read: motorsportscalendar.com decides which races there are and when,
> and Wikipedia adds what it lacks (race day, place, round number), or stands in when it is down. Each published event may carry `status`: `confirmed`
> (another source agrees), `provisional` (times from an unofficial source), `to_check` (contradicted
> and nobody agrees), or nothing. A race of the next two weeks that is newly `to_check` fails the run
> once, which makes GitHub send a mail. WEC and ELMS times are never taken from
> motorsportscalendar.com: it reads their local times as Paris time. The manual process below is kept for reference.
> Its gap tracker `review.md` held only 2026 events and has been removed.

This is the single source of truth for the schedule-update *process*. There is no separate
`update.md`; if one resurfaces in the repo, treat this file as authoritative and delete it.

Structural validation is **not** done by hand — it lives in `tools/validate_schedule.py`, which
wraps `custom_components/gridsync/schedule_validation.py` so that this pipeline and the
integration enforce one shared definition of "valid". Run it before replacing the live file:

```
py -3.13 tools/validate_schedule.py <path>
```

Exit 0 means structurally valid; exit 1 means do not ship. Warnings are advisory and do not fail
the run. What the script cannot check — whether a UTC conversion is right for that venue on that
date — is still on you; see the Validation Checklist at the end for the split.

## What To Do When Asked To "Update Schedule"

Fetch the next 3 upcoming events for all 13 series, confirm each one against primary and
secondary sources, and overwrite:

```
D:\HA\integrations\motorsport\gridsync_v3\custom_components\gridsync\motorsport_schedule.json
```

Also read/maintain a persistent gap tracker at:

```
D:\HA\integrations\motorsport\gridsync_v3\tools\review.md
```

---

## Goal & Invariant

Every one of the 13 series ends the run with **exactly 3 upcoming events** (`end_date >= today`).
A series may end up short for exactly two reasons, and the summary must say which: the season
genuinely has fewer rounds left, or a needed round isn't published anywhere yet. Never invent a
round to hit the number.

Nothing about file structure, key names, or field shapes changes between runs — only the
*contents* of `series.<key>.events[]`, plus `version` and `last_updated`, are touched. **Do not
add fields to the JSON**, even helpful ones (see "Recording the conversion" below for where
provenance goes instead). Home Assistant consumes this file and may not tolerate unknown keys.

---

## Time Model — Read This Before Writing Any Timestamp

This is the part that goes wrong most often. Two different kinds of value live in this file and
they are **not** in the same timezone:

| Field | Timezone | Format |
|---|---|---|
| `start_date`, `end_date` | **Local time at the circuit** — the calendar dates as the promoter/broadcaster advertises the event | `YYYY-MM-DD`, no zone suffix |
| `sessions.*.start`, `sessions.*.end` | **UTC**, always | `YYYY-MM-DDTHH:MM:SSZ` |
| `last_updated` | **UTC** | `YYYY-MM-DDTHH:MM:SSZ` |
| "today" (for the `end_date >= today` invariant) | **UTC date** — matches `coordinator.py` | — |

### Consequence: UTC session times legitimately fall outside the local date range

This is expected behaviour, not a validation failure:

- **Far east (Japan, Australia, Singapore, Qatar):** morning local sessions land on the *previous*
  UTC day. Bathurst practice at 09:00 Sunday AEDT is `22:00 Saturday UTC`.
- **Far west (US West Coast, Mexico, Brazil):** evening local races land on the *next* UTC day.
  A NASCAR race at 20:00 Sunday EDT is `00:00 Monday UTC`.

Never "fix" a session by shifting it back inside the date window. Never adjust `start_date`/
`end_date` to accommodate a UTC session time. The dates describe the local race weekend; the
session instants describe absolute time.

### Conversion procedure (do this per session, not per event)

1. Identify the circuit's **IANA timezone**, not a country. Not "Australia" — `Australia/Sydney`
   for Bathurst, `Australia/Adelaide` for The Bend. Not "Brazil" — `America/Sao_Paulo`.
2. Determine the UTC offset **in effect on that specific date**, not today's offset. A round in
   late October in Europe may be on either side of the DST boundary; a round in Australia in
   April likewise.
3. Subtract the offset from local time to get UTC. Sanity-check the sign: for zones *ahead* of
   UTC (Europe, Asia, Australia) the UTC time is *earlier*; for zones *behind* (Americas) it's
   *later*.
4. Let the date roll over if it rolls over. See above.
5. Seconds are always `:00`. Never invent sub-minute precision.

**Never copy a UTC value from another round.** Every session's UTC stamp is derived from *that
venue's* local time and *that date's* offset — never reused from a sibling round, a previous
season, or the same series at a different circuit, even when the local schedule looks identical.
Two rounds sharing a UTC time is only valid if they genuinely share an offset; if a series runs
its races at a fixed local hour, the UTC values must differ wherever the offsets differ. When a
series does keep a fixed local start time, state that local time in the summary alongside each
event's offset, so a mismatch is visible at a glance.

### Timezone traps that have caused errors

- **DST transition weekends.** EU clocks change the last Sunday of March and October; US clocks
  the second Sunday of March and first Sunday of November — *these are different dates*, so for
  a late-March or late-October/early-November round, Europe and the US are temporarily at an
  unusual offset from each other. A weekend can start in one offset and end in another: convert
  each session against the offset in force on **that session's own date**.
- **Southern-hemisphere DST is inverted.** Australian DST runs roughly October–April. A Supercars
  round in December is AEDT (+11), in July is AEST (+10).
- **Half-hour and quarter-hour offsets are real.** `Australia/Adelaide` is +9:30/+10:30.
  `Asia/Kolkata` is +5:30. Don't round to the nearest hour.
- **Zones that don't observe DST at all.** `Asia/Tokyo` (+9), `Asia/Dubai` (+4),
  `Asia/Qatar` (+3), `America/Phoenix` (−7), `Asia/Shanghai` (+8), `Asia/Singapore` (+8) —
  constant year-round.
- **US states split across zones.** Indianapolis is `America/Indiana/Indianapolis` (Eastern);
  most of Indiana observes DST but not all of the state historically did.
- **Never reuse the offset from a previous round** of the same series at a different venue, or
  from the same venue in a different season.

### Recording the conversion

Because the JSON stores only UTC and the schema can't change, the local source time is otherwise
unrecoverable. For **any event whose times came from a secondary source or that sits near a DST
boundary**, record in its `review.md` entry: the IANA zone used, the offset applied, and one
worked example (local → UTC). This is what makes a wrong conversion findable next run.

For everything else, state the zone and offset per event in the run summary.

---

## Integration Constraints (verified against `coordinator.py` / `sensor.py`)

These are what the consuming code actually requires. Violating the required-keys list raises
`KeyError` inside `_process_schedule`, which surfaces as `UpdateFailed` and takes **every** series
offline, not just the bad one.

**Required on every series** — accessed by direct index, no default:
`name`, `short_name`, `events` (may be `[]`, but the key must exist).
Optional (accessed with `.get`): `logo`, `color`.

**Required on every event** — accessed by direct index, no default:
`name`, `track`, `location`, `round`, `start_date`, `end_date`.
Optional (accessed with `.get`): `flag`, `sessions`.

**`start_date`/`end_date` must be bare `YYYY-MM-DD`.** They go through
`datetime.fromisoformat(...).date()`. Never add a time component, `Z`, or an offset.

**`"sessions": {}` is safe.** `_find_next_session` returns `(None, None)` on an empty dict and
`_find_event`'s `all_done` check short-circuits to `False`. A date/venue-only event works and
still produces a correct `days_until`.

**Every session's `start` must be a non-empty ISO string.** The `all_done` comprehension in
`_find_event` calls `datetime.fromisoformat()` with **no try/except** — a null, empty, or
malformed `start` raises and kills the whole coordinator update. (`_find_next_session` does catch,
so the failure is only reachable via the in-progress-event path, which makes it intermittent and
hard to spot.) If a session's time is unknown, omit the session key entirely — never emit
`"start": null`.

**`version` and `last_updated` are never read.** Neither the coordinator nor the sensor parses
them, so their format is free. They exist for human diffing only; the "version must differ"
checklist item is cosmetic hygiene, not a runtime requirement.

**`end` is never read either.** The coordinator only ever reads `start`. The `end`-time rules in
this file are for correctness and downstream templates, not integration compatibility — but keep
following them, since dashboard cards read from the `sessions` attribute directly.

**Only the first relevant event is surfaced.** `_find_event` returns one event; events 2 and 3 are
never displayed. The 3-event invariant exists to reduce run frequency, not because the sensor
shows three.

---

## Accepted Simplifications

**"Today" is the UTC date.** The integration computes `today = datetime.now(timezone.utc).date()`
and compares it against local `start_date`/`end_date`, so this file's pruning step uses the UTC
date too — matching the runtime rather than being more precise than it. Consequence: for
far-eastern venues the local race day can begin while `days_until` still reads `1`, and for
far-western venues the reverse. This is a display imprecision of at most one day that self-corrects
on the next poll. Do not add timezone machinery to the pruning step or to `days_until`.

---

## Series Metadata (13 series)

Treat this table as a **fallback reference only**. The actual source of truth for name/short_name/
logo/color on any given run is the *current* schedule file — read it first and reuse its values.
Use this table only if a series is missing entirely (shouldn't happen) or the current file is
corrupted.

```json
{
  "f1":        { "name": "Formula 1",                               "short_name": "F1",        "logo": "f1.png",        "color": "#E10600" },
  "f2":        { "name": "FIA Formula 2",                           "short_name": "F2",        "logo": "f2.png",        "color": "#004267" },
  "f3":        { "name": "FIA Formula 3",                           "short_name": "F3",        "logo": "f3.png",        "color": "#676767" },
  "wec":       { "name": "FIA World Endurance Championship",        "short_name": "WEC",       "logo": "wec.png",       "color": "#00B9FF" },
  "indycar":   { "name": "NTT IndyCar Series",                      "short_name": "IndyCar",   "logo": "indycar.png",   "color": "#0072BC" },
  "nascar":    { "name": "NASCAR Cup Series",                       "short_name": "NASCAR",    "logo": "nascar.png",    "color": "#FFD700" },
  "imsa":      { "name": "IMSA WeatherTech SportsCar Championship", "short_name": "IMSA",      "logo": "imsa.png",      "color": "#E51B24" },
  "wrc":       { "name": "World Rally Championship",                "short_name": "WRC",       "logo": "wrc.png",       "color": "#E0E0E0" },
  "nls":       { "name": "Nürburgring Langstrecken-Serie",          "short_name": "NLS",       "logo": "nls.png",       "color": "#067748" },
  "supercars": { "name": "Supercars Championship",                  "short_name": "Supercars", "logo": "supercars.png", "color": "#EE3123" },
  "btcc":      { "name": "British Touring Car Championship",        "short_name": "BTCC",      "logo": "btcc.png",      "color": "#0012FF" },
  "gtwce":     { "name": "GT World Challenge Europe",               "short_name": "GTWCE",     "logo": "gtwce.png",     "color": "#E31E12" },
  "elms":      { "name": "European Le Mans Series",                 "short_name": "ELMS",      "logo": "elms.png",      "color": "#FF5F00" },
  "motogp":    { "name": "MotoGP World Championship",                "short_name": "MotoGP",    "logo": "motogp.png",    "color": "#C8102E" },
  "moto2":     { "name": "Moto2 World Championship",                 "short_name": "Moto2",     "logo": "moto2.png",     "color": "#F58220" },
  "moto3":     { "name": "Moto3 World Championship",                 "short_name": "Moto3",     "logo": "moto3.png",     "color": "#7B3FA0" }
}
```

---

## Official (Primary) Sources

| Series | URL |
|--------|-----|
| f1 | https://www.formula1.com/en/racing/2026 |
| f2 | https://www.fiaformula2.com/en/racing/2026 |
| f3 | https://www.fiaformula3.com/en/racing/2026 *(inferred from f1/f2's shared template — not independently confirmed)* |
| wec | https://www.fiawec.com/en/race/ |
| indycar | https://www.indycar.com/schedule |
| nascar | https://www.nascar.com/races/ |
| imsa | https://www.imsa.com/schedule/ |
| wrc | https://www.wrc.com/en/events/ |
| nls | https://www.nuerburgring-langstrecken-serie.de *(calendar at `/language/en/calendar-nurburgring-langstrecken-serie-2026/`, per-round detail at `/language/de/2026-<slug>/`)*; https://www.24h-rennen.de covers only the 24h race, use as supplementary. **Not `nls.info`** — that is an unrelated Nordic teachers' organisation, listed here in error until 2026-08-26 |
| supercars | https://www.supercars.com/racing/ |
| btcc | https://www.btcc.net/btcc/schedule/ |
| gtwce | https://www.gt-world-challenge-europe.com/calendar |
| elms | https://www.europeanlemansseries.com/en/calendar |

**Timezone caveat on official sources:** many of these render session times in the *visitor's*
timezone via JavaScript, or in the series' home timezone, without labelling which. Before trusting
a time, establish which zone the page is presenting. If the page doesn't say, treat the times as
unconfirmed and corroborate against a source that states its zone explicitly.

**F1/F2/F3 fetch pattern**: the URL above is a season index listing all rounds. Each round also
has its own detail subpage at `<base_url>/<round-slug>` (e.g.
`https://www.fiaformula2.com/en/racing/2026/monza`). Fetch the index **once per series per run**
to confirm the round list and dates, then fetch each needed round's own subpage for its session
schedule. Don't re-fetch the index for each of the 3 events.

## Secondary Sources (checked every time, not just as a fallback)

- `lightsouts.com/<series-slug>` for most series — gives pre-converted UTC times and a
  several-round lookahead. Useful for corroboration, but **a pre-converted UTC time is still a
  third party's arithmetic**: treat it as a check on your own conversion, never as a substitute
  for doing it. If it disagrees with your conversion, re-derive from local time and identify
  which of you is wrong before proceeding.
- Wikipedia season articles — most reliable for round-numbering disputes and NLS round dates.
- Motorsport.com / Sportscar365 as general secondary corroboration where the above don't cover
  a series.

---

## JSON Schema

```json
{
  "version": "YYYY.M.D.N",
  "last_updated": "YYYY-MM-DDTHH:MM:SSZ",
  "series": {
    "series_key": {
      "name": "Full Series Name",
      "short_name": "Short",
      "logo": "key.png",
      "color": "#XXXXXX",
      "events": [
        {
          "round": 1,
          "name": "Event Name",
          "track": "Track Name",
          "location": "City, Country",
          "flag": "🏁",
          "start_date": "YYYY-MM-DD",
          "end_date": "YYYY-MM-DD",
          "sessions": {
            "session_key": {
              "start": "YYYY-MM-DDTHH:MM:SSZ",
              "end": "YYYY-MM-DDTHH:MM:SSZ"
            }
          }
        }
      ]
    }
  }
}
```

`end` is either a UTC timestamp string or JSON `null` — the bare literal `null`, never the string
`"null"`.

`version` is `YYYY.M.D.N` where `N` starts at `1` and increments for each additional run on the
same date. Read the previous file's version first: if its date part matches today, increment `N`;
otherwise reset to `1`. Two runs on one day must not produce the same version string.

**File writing:** UTF-8, no BOM, LF line endings, `ensure_ascii=false` so flag emoji survive
as characters rather than escapes.

---

## Valid Session Keys

```
practice1, practice2, practice3, practice4, practice5, practice, free_practice,
qualifying, qualifying1, qualifying2, qualifying_day1, qualifying_day2,
qualifying_race, qualifying_race1, qualifying_race2,
top_qualifying, sprint_qualifying, sprint, sprint_race, feature_race,
hyperpole, hyperpole1, hyperpole2, test_day, warmup,
carb_day, duel1, duel2, shakedown, day1, day2, day3, power_stage,
race, race1, race2, race3
```

---

## The Update Loop

### Step 0 — Load context (before any fetching)

1. Read the current `motorsport_schedule.json` — use it for series metadata and as the base to
   diff against. Note its `version`.
2. **Back it up** to `motorsport_schedule.json.bak` (overwriting any previous backup) before
   anything else. This file is live in Home Assistant.
3. Read `review.md` if it exists. Every entry names an event whose data is provisional; those get
   re-checked against primary during Step 1 along with all other kept events. Treat `review.md` as
   a list of *known* gaps, not an exhaustive one — an event's absence from it is not evidence that
   it was ever confirmed.
4. Establish today's UTC date by running it, not by assuming or asking:

   ```
   python -c "import datetime; print(datetime.datetime.now(datetime.timezone.utc).date())"
   ```

   (PowerShell equivalent: `(Get-Date).ToUniversalTime().ToString('yyyy-MM-dd')`.) It must be the
   **UTC** date, since that's what `coordinator.py` compares against — the local date is
   ahead of UTC by 2–3 hours and will differ late in the evening. Only ask the user if the command
   fails.

### Step 1 — Outer loop: for each of the 13 series

a. Classify every existing event: `end_date < today` → remove it; `end_date >= today` → keep it.
b. `needed = 3 - (number kept)`
c. **Fetch the series' primary source once, regardless of `needed`.** Kept events are not trusted
   on the strength of having been written in a previous run — see "Re-verifying Kept Events"
   below. Even when `needed == 0`, the primary fetch happens and every kept event is re-checked
   against it.
d. Then enter the inner loop for `needed` new events, most-imminent first, reusing the primary
   fetch from step (c).

### Re-verifying Kept Events

An event survives into this run because its `end_date` hasn't passed — that says nothing about
whether its data was ever confirmed. Events get written from secondary sources, from provisional
timetables, or by pattern-matching a sibling round, and without a re-check those values are
permanent.

For every kept event, against the primary source fetched in step (c):

1. **Date and venue** — confirm unchanged. Rounds get moved, renamed, and cancelled mid-season.
2. **Session times** — if primary now publishes a timetable, re-derive the UTC values from it and
   overwrite whatever is in the file. Do not assume the existing values are already correct
   because they look plausible.
3. **If primary still has no timetable**, leave the existing values and ensure a `review.md` entry
   exists for the event, creating one if it's missing.
4. Report any value that changed in the run summary, with old → new. A kept event silently
   changing is exactly the thing that needs to be visible.

**On the first run under these instructions, treat every kept event as unverified**, whether or
not `review.md` mentions it. `review.md` only tracks events flagged since it started being
maintained; anything written before that is unmarked and indistinguishable from confirmed data.
After this run, the flags are trustworthy and the re-check can lean on them — but the primary
fetch still happens every run for every series.

**Cross-check kept events against the new ones too.** A kept event and a freshly-fetched one in
the same series should agree on that series' local start-time pattern. Where they don't, the kept
one is the more likely suspect: it's older and had less scrutiny.

### Step 2 — Inner loop: for each new event needed, one at a time

1. Fetch the series' **primary** source (reusing the season index already fetched this run, if
   applicable — see the F1/F2/F3 note).
2. Also fetch a **secondary** source — always, not conditionally.
3. Resolve the event's date, venue, round number, and session schedule:
   - **Primary has full data** → confirmed. Secondary is used only to sanity-check, not to
     override anything.
   - **Primary and secondary disagree** → primary wins, no exception. This is a resolved
     conflict, not a gap — no `review.md` entry needed. *(Exception: if the disagreement is
     purely a UTC conversion discrepancy and re-derivation shows primary's own conversion is
     arithmetically wrong, use the correct conversion of primary's stated local time and note it
     in the summary.)*
   - **Primary is silent or incomplete** (typically: an event more than ~30 days out, before the
     circuit has published its hour-by-hour timetable):
     - **F2/F3 special case**: if F1's own primary source already confirms that round's
       date/venue, inherit `start_date`/`end_date`/venue from F1. This counts as **confirmed**,
       no flag — F2/F3 can't diverge from F1's weekend. **This only applies to rounds F2/F3
       actually attend.** F2/F3 support a subset of the F1 calendar (~14 of ~24 rounds), so never
       use F1's calendar to determine *which* rounds exist for F2/F3 — only to confirm the dates
       of a round already established as an F2/F3 round. Their own session times are separate
       (see below).
     - For whatever is still unconfirmed after that (usually: detailed session times) → use the
       secondary source as a stand-in, and add or update an entry in `review.md`.
     - If a session is listed as TBC/TBA on primary and absent from secondary, **omit the session
       key entirely** rather than guessing a time, and never emit `"start": null` — see
       "Integration Constraints". Flag it in `review.md`.
     - **Nothing anywhere** (neither primary nor secondary has the round yet): if the date and
       venue are known but no timetable exists, **emit the event with `"sessions": {}`**. This is
       verified safe and keeps `days_until` working. If not even the date and venue are known,
       leave the series short and flag it in `review.md` as *"short pending publication"*,
       distinct from the season-end case (*"season has fewer rounds remaining"*).

       A series that drops to **zero** upcoming events renders in Home Assistant as
       *"Season Complete"* — actively misleading when the real cause is unpublished data. Prefer
       the stub over running short whenever a date and venue exist, and if a series does hit zero,
       say so prominently in the summary rather than only in `review.md`.
4. Convert every confirmed local time to UTC following the "Time Model" section above. Identify
   the IANA zone and the offset in force on that date; use secondary as a check, not ground truth.
5. Apply the session `end`-time rule (below) to every session in the event.
6. Confirm this one event is fully built and internally consistent **before** moving to the next.
   Don't batch-build all 3 events for a series and validate at the very end — check each one as
   it's produced, so an error surfaces locally instead of getting buried in a bigger diff.
7. Move to the next needed event for this series.

**Cancelled or postponed rounds:** if primary shows a round cancelled, skip it and take the next
one (leaving a gap in round numbers — expected, see validation). If postponed to a date not yet
announced, skip it and note it in the summary.

### Step 3 — Series complete

Once a series has 3 confirmed events, move to the next series in the outer loop.

### Step 4 — Finalize

1. Rebuild the full JSON. Set `version` per the rule above; set `last_updated` to the current
   UTC timestamp.
2. Write to a temporary file first, then run `py -3.13 tools/validate_schedule.py <temp-path>`.
   A non-zero exit means stop and fix — never replace the live file with output the script
   rejected. Once it exits 0, work through the by-hand half of the Validation Checklist, and only
   then replace the schedule file.
3. Update `review.md`: remove entries resolved this run, add any new ones.
4. Print a summary: per series, what was removed and what was added, the timezone and offset used
   for each new event, plus anything currently flagged in `review.md`.

---

## Session `end` Time Rule

| Session type | `end` value | Why |
|---|---|---|
| Practice (`practice`, `practice1-5`, `free_practice`) | `start` + published session length | Fixed-duration by regulation |
| Qualifying / Sprint Qualifying / Hyperpole | `start` + published session length | Fixed-duration by regulation |
| Shakedown (WRC) | `start` + published window | Fixed-duration by regulation |
| Races/stages decided by **laps or checkered flag** (F1, F2, F3, IndyCar, NASCAR, Supercars, BTCC, WRC day stages & power stage) | `null` | Finish time isn't fixed in advance |
| Races run to a **fixed time budget** ("6 Hours of...", "24 Hours of...", GTWCE sprint races, ELMS/NLS timed races) | `start` + the stated race duration | The duration itself is the regulation |

If the event name contains a duration ("X Hours of...") or the format is a fixed-clock sprint
race (GTWCE Sprint Cup), always compute `end`. Otherwise leave race/sprint/stage sessions'
`end` as `null`.

`end` is computed by adding the duration to the **UTC** `start`, after conversion — never add
the duration in local time and convert the result separately, or a DST transition mid-session
will corrupt it. A 24-hour race that spans a clock change still has a 24-hour UTC duration.

---

## `review.md` — Persistent Gap Tracker

Not a one-off report printed at the end of a run — a living file, read at Step 0.3 and re-checked
against primary during Step 1, pruned as gaps get resolved by later official publications. It
records *known* gaps only: an event missing from it has not necessarily been confirmed, which is
why every kept event is re-verified regardless.

Each entry needs:
- Series
- Event name / round number
- What's unconfirmed (session times only, or the whole event's date/venue)
- Which secondary source is standing in for the missing piece
- **IANA timezone and UTC offset used, plus one worked local → UTC example**
- Date first flagged (so staleness is visible)

An entry is removed once the primary source publishes the missing data on a subsequent run.

---

## Series-Specific Format Notes

- **F1 sprint weekend:** `practice1`, `sprint_qualifying`, `sprint`, `qualifying`, `race` (no
  `practice2`/`practice3`).
- **F1 standard weekend:** `practice1`, `practice2`, `practice3`, `qualifying`, `race`.
- **F2/F3:** One `free_practice` session, then `qualifying`, `sprint_race`, `feature_race`. (F2/F3
  do run a practice session — don't omit it.)
- **NASCAR:** `qualifying` + `race` only, no practice.
- **IndyCar road/street:** `qualifying` + `race` only.
- **IndyCar Indy 500:** Special multi-week format — `practice1`-`practice4`, `qualifying_day1`,
  `qualifying_day2`, `practice5`, `carb_day`, `race`. Note this event spans more than one weekend,
  so its `start_date`/`end_date` range is unusually wide — not an error.
- **BTCC:** Includes `qualifying_race` between qualifying and race day — this is correct, not an
  error.
- **NLS 24h qualifiers:** Use `qualifying_race1` / `qualifying_race2` as separate keys.
- **GTWCE round format varies by venue, not uniformly "Endurance Cup" vs "Sprint Cup":**
  - Monza — 3H endurance race (single `race` session)
  - Paul Ricard — 6H endurance race (single `race` session)
  - Spa — 24 Hours of Spa (single `race` session, multi-day span; `end` = start + 24h, and
    `end_date` must cover the day the race finishes)
  - Sprint Cup rounds (Misano, Magny-Cours, Zandvoort, etc.) — `race1` + `race2`, ~1h each
- **WRC:** shakedown, days and Power Stage are published with their start only. `live_window` on
  the event says when the rally counts as live: 00:00 on the first day to 23:59 on the last, in the
  rally's own time zone.
- **Session ends:** a source's own end always wins. Without one, practice and timed races get the
  usual length from `calendar_sync/lengths.py`, marked `"estimated": true`. IndyCar practice, most qualifying and races
  over a distance stay `null`.
- **Supercars:** `qualifying1` + `race1` + `qualifying2` + `race2` (two race days). Australian
  venues span multiple zones (`Australia/Sydney`, `Australia/Adelaide` at +9:30/+10:30,
  `Australia/Perth` with no DST) — resolve per venue, and expect UTC dates to precede local ones.
- **WEC/ELMS/GTWCE:** Qualifying often falls the day before `start_date` — this is valid, not a
  bounds error.

---

## Validation Checklist

### Step A — run the script (mechanical checks)

```
py -3.13 tools/validate_schedule.py <path-to-temporary-file>
```

Exit 1 means do not ship, full stop. It already covers, so you do not need to eyeball them:
JSON parses; UTF-8 with no BOM; LF endings; every expected series present; series `name`/
`short_name`/`events` present; event `name`/`track`/`location`/`round`/`start_date`/`end_date`
present; dates bare `YYYY-MM-DD`; `start_date <= end_date`; `end_date >= today` (UTC); no null,
empty or malformed session `start`; timestamps `...THH:MM:00Z`; session keys from the valid list;
`end` strictly after `start`; no overlapping sessions; no duplicate round numbers; at most 3
events per series.

Its **warnings** are advisory but each one wants a sentence in the run summary: fewer than 3
events, an event with `sessions: {}`, a round-numbering gap, events or sessions out of
chronological order, a missing `flag`/`logo`/`color`.

### Step B — check by hand (judgment the script cannot make)

- [ ] Every series has exactly 3 events, or fewer with the reason stated in the summary as either
      "season has fewer rounds remaining" or "short pending publication".
- [ ] Session `end` values follow the rule above (fixed-duration sessions filled in; lap/
      checkered-flag races null unless it's a named-duration endurance race). The script checks
      that `end` is *after* `start`, never that it is the *right* end.
- [ ] **Timezone sanity, per event:** the local time implied by the UTC session times matches the
      timetable the primary source published. Spot-check the race session by converting back.
      A conversion that lands a race at 03:00 local is almost certainly a sign error.
- [ ] Every **kept** event was re-checked against primary this run — date, venue, and session
      times — and any change reported old → new in the summary. Kept events are never carried
      over unexamined.
- [ ] **Cross-round consistency:** for each series, list the race sessions' *local* times side by
      side. A series that runs to a fixed local start time should show the same local hour at every
      venue and *different* UTC values wherever offsets differ. Identical UTC across venues in
      different offsets means a value was copied instead of converted — go back and re-derive.
- [ ] Sessions falling outside the local `start_date`/`end_date` window are explained by either
      the day-before qualifying case or UTC date rollover at a far-east/far-west venue — not by
      an unexplained bounds violation. Do not "correct" legitimate rollover.
- [ ] `version` differs from and sorts after the previous file's version.
- [ ] `last_updated` is a UTC timestamp, not a bare date.
- [ ] Any event relying on secondary-source data has a corresponding `review.md` entry with its
      timezone and offset recorded, and any event that no longer needs one has had its entry
      removed.
- [ ] Backup `.bak` exists from this run before the live file is replaced.
