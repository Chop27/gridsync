# How the calendar is made

This page explains where every date and time in GridSync comes from, how wrong data is kept out, and where the weak spots are. If you know a better source or a better method, [please tell us](#help-wanted).

- [The short version](#the-short-version)
- [Which source wins](#which-source-wins)
- [What each series has](#what-each-series-has)
- [Checks before anything is published](#checks-before-anything-is-published)
- [When a session ends](#when-a-session-ends)
- [Upcoming, live or finished](#upcoming-live-or-finished)
- [Help wanted](#help-wanted)
- [Run it yourself](#run-it-yourself)

## The short version

```mermaid
flowchart LR
    A[Official series sites] --> C[Update script<br>on GitHub]
    B[Other calendars<br>to check and fill gaps] --> C
    C --> D{Plausible<br>and valid?}
    D -- yes --> E[(motorsport_schedule.json)]
    D -- no --> F[Keep the old data<br>and report it]
    E --> G[Your Home Assistant]
```

1. A GitHub job runs [`tools/update_calendar.py`](../tools/update_calendar.py). It re-reads the whole season every day, and the next events of each series every six hours from Friday to Sunday. GitHub can start a job late.
2. The script reads each series' source, compares it with other calendars and decides what to believe.
3. It writes the next three events of each series to [`motorsport_schedule.json`](../custom_components/gridsync/motorsport_schedule.json). The whole season is kept in [`tools/calendar_state.json`](../tools/calendar_state.json).
4. Your Home Assistant downloads that one file once a day, or every six hours while one of your series is racing. It never reads the calendar sites itself.

There is no server, no account and no API key. The report of every run is public on the [Actions page](https://github.com/Chop27/gridsync/actions/workflows/update-calendar.yml).

## Which source wins

| Trust | Source | Used for |
|:---:|---|---|
| 1 | The series' own site or data feed | Everything it publishes. It always wins |
| 2 | motorsportscalendar.com | Checks dates and race times, and fills in missing ones |
| 3 | ESPN | The same, for F1, IndyCar and NASCAR |
| 4 | Wikipedia | Last resort: dates only |

- When unofficial sources disagree, **two that agree outvote a more trusted one**. They never outvote the official site.
- A date or time from a weaker source is replaced as soon as a better source publishes it.
- motorsport.com would rank above ESPN, but it refuses scripts, so it is not read. GridSync does not try to get around sites that block it.
- lightsouts.com gives a further check of race times in the last two weeks before a race. The FIA's calendar is compared with the F3, WEC and WRC dates, and differences are reported.

Each event carries the result:

| Status | Meaning |
|---|---|
| `confirmed` | Another source agrees on the race time or, where there is no time to compare, on the date |
| `provisional` | The times come from an unofficial source |
| `to_check` | Another source contradicts it and none agrees |
| none | Nothing to compare with yet |

## What each series has

This is the situation for the 2027 season on 1 January 2027. It improves as series publish their timetables.

| Series | Main source | What it gives | What is missing |
|---|---|---|---|
| F1 | formula1.com | All dates and session times | Nothing |
| F2, F3 | fiaformula2.com, fiaformula3.com | Dates and session times, once the season is there | The 2027 season. Until then dates come from Wikipedia, and only if they fall on an F1 weekend |
| WEC, ELMS | fiawec.com, europeanlemansseries.com | Dates and race times | Practice and qualifying, until the event page lists them |
| IndyCar | indycar.com | Dates and race times | Practice and qualifying, until the event page lists them |
| NASCAR | The schedule feed behind nascar.com | Dates | Most start times, until the feed has them. For races within 60 days they come from motorsportscalendar.com or ESPN |
| IMSA | motorsportscalendar.com, Wikipedia | Dates, and times close to the race | An official source a script can read. IMSA publishes timetables as PDF, and those are [typed in by hand](../tools/calendar_sync/imsa_sessions.json) |
| WRC | motorsportscalendar.com, Wikipedia | Dates, and the start of each day, the shakedown and the Power Stage close to the rally | An official source a script can read |
| GT World Challenge Europe | gt-world-challenge-europe.com | Dates | Session times |
| NLS | nuerburgring-langstrecken-serie.de | Dates | Session times |
| MotoGP, Moto2, Moto3 | The data service behind motogp.com | Dates, and session times of the next round | Times of later rounds, until they are published |

## Checks before anything is published

**Does it make sense?** An event is refused if a session is outside its weekend, starts before 06:00 at the track, overlaps another session or comes after the race. All times are calculated in the circuit's own time zone and stored in UTC.

**Is it a real change?** New information is added at once. A date or time that *changes* has to be seen twice, at least two hours apart, before it replaces the old one. If another source confirms a new race time in the last two weeks before the race, it is accepted immediately.

**Did a race disappear?** It is removed after it has been missing from the source on three different days. If more than half of a season vanishes at once, the page is treated as broken and nothing is removed.

**Is a site down?** That series keeps its last good data and the others carry on. After three days the job fails on purpose, so that the maintainer gets an email. The same happens, once, when a race in the next two weeks is contradicted.

**Is the file valid?** The result must pass the same [validator](../custom_components/gridsync/schedule_validation.py) that runs inside Home Assistant. A series that fails keeps its old data, and your Home Assistant refuses a broken file as well.

## When a session ends

Most sources say when a session starts, not when it ends. GridSync handles that in this order:

1. **The source's own end time**, when it gives one.
2. **The usual length**, for sessions that run to the clock: practice in most series, and races over a fixed time. These ends are marked `"estimated": true`.
3. **No end time**, for sessions that red flags can move: races over a distance, IndyCar practice and most qualifying. `end` is then `null`.

The lengths are in [`tools/calendar_sync/lengths.py`](../tools/calendar_sync/lengths.py). The Le Mans practice lengths still have to be checked against an official timetable.

## Upcoming, live or finished

This part runs in your Home Assistant, in [`live.py`](../custom_components/gridsync/live.py).

A session that runs to the clock is finished at its end time. For the others, GridSync asks the series' own timing whether the session is over. It starts shortly before the usual end, asks every ten minutes, and stops when the session has finished. Outside those moments it asks nothing.

| Series | Timing source | If that gives no answer |
|---|---|---|
| F1 | F1 live timing | ESPN |
| F2, F3 | The live timing of fiaformula2.com | Planned end plus 20 minutes |
| IndyCar | The IndyCar leaderboard | ESPN, for races |
| NASCAR | The NASCAR live feed | ESPN, for races |
| MotoGP, Moto2, Moto3 | MotoGP live timing | Planned end plus 20 minutes |
| WEC, IMSA qualifying | None yet | Planned end plus 20 minutes |
| WEC, IMSA races, ELMS, GT World Challenge Europe, NLS | Not needed, they run to the clock | |
| WRC | Not needed. A rally is live from 00:00 on its first day to 23:59 on its last, in its own time zone | |

If none of the sources answers, the planned end plus 20 minutes is always the fallback. This is new and has not been tested through a full season.

## Help wanted

These are the weak spots. A link to a public page, feed or timetable that a script is allowed to read is enough to help.

- **IMSA:** an official timetable that is not a PDF.
- **WRC:** an official calendar or itinerary that a script can read.
- **F2 and F3:** official dates earlier than the series' own sites show them.
- **GT World Challenge Europe and NLS:** session times.
- **NASCAR:** start times, practice and qualifying for the whole season.
- **WEC and IMSA:** live timing that is free to use and says when qualifying is over.
- **WorldSBK:** any reliable calendar with session times, so that the series can be added.

[Open an issue](https://github.com/Chop27/gridsync/issues) with the link and what it covers. Ideas for a completely different approach are just as welcome.

## Run it yourself

You need Python 3.13. On Windows, also run `pip install tzdata`.

```bash
# Read all sources and show what would change, without writing anything
python tools/update_calendar.py --full --dry-run

# Run the tests
python -m unittest discover -s tools/tests

# Validate the calendar file
python tools/validate_schedule.py
```

| File | What it does |
|---|---|
| [`tools/calendar_sync/sources.py`](../tools/calendar_sync/sources.py) | One reader per official site |
| [`tools/calendar_sync/others.py`](../tools/calendar_sync/others.py) | The unofficial calendars, for checks and gaps |
| [`tools/calendar_sync/engine.py`](../tools/calendar_sync/engine.py) | Decides what to believe |
| [`tools/calendar_sync/lengths.py`](../tools/calendar_sync/lengths.py) | Session lengths |
| [`.github/workflows/update-calendar.yml`](../.github/workflows/update-calendar.yml) | The schedule of the automatic job |

To add a series, write a reader in `sources.py` that returns its events and register it in `READERS`. Then add the series to `const.py` and to the calendar file, and add a test with a sample of the source.

Please keep it polite: few requests, a clear user agent, and no workarounds for sites that say no.
