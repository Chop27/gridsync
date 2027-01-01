"""Update motorsport_schedule.json from the official calendars.

Usage: python tools/update_calendar.py [--full] [--dry-run]

Default: re-reads the next three events of each series. --full re-reads the season.
Nothing is written unless the integration's own validator accepts the result; a series
that fails keeps its previous data. Exits 1 when a series has been failing for three
days, or once when another source contradicts a race of the next two weeks, so that
GitHub sends a mail; the calendar is still written in that case.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "custom_components" / "gridsync"
sys.path[:0] = [str(ROOT / "tools"), str(PACKAGE)]

from calendar_sync import engine, others, sources  # noqa: E402
from calendar_sync.common import NotPublished, SourceError  # noqa: E402
from const import SERIES  # noqa: E402,F401
from schedule_validation import validate_schedule  # noqa: E402

SCHEDULE = PACKAGE / "motorsport_schedule.json"
STATE = ROOT / "tools" / "calendar_state.json"
ALARM_DAYS = 3
HEARTBEAT_DAYS = 30


def read_series(key: str, state: dict, now: datetime, full: bool) -> tuple[dict, set | None, dict, list[str]]:
    """Read one series from its official source, plus the sources that check it."""
    stored = state.get("events", {})
    today = now.date().isoformat()
    ahead = sorted((e["start_date"], s) for s, e in stored.items() if e["end_date"] >= today)
    near = {s for _, s in ahead[: engine.EVENTS_PUBLISHED + 1]}
    only = None if full or not near else near
    notes: list[str] = []
    official: dict = {}
    missing_years: list[int] = []
    years: list[int] = []
    wiki_error: SourceError | None = None
    for year in (now.year, now.year + 1):
        has_events = any(e["start_date"][:4] == str(year) for _, e in stored.items() if e["end_date"] >= today)
        if year > now.year and now.month < 9 and not has_events:
            continue
        try:
            official.update(sources.READERS[key](key, year, only))
        except SourceError as err:
            absent = isinstance(err, NotPublished)
            if key in others.NO_OFFICIAL:  # Wikipedia is the last resort: go on without it
                if not absent:
                    wiki_error = err
                official.update(stored_base(stored, year, today))
            elif absent and has_events:
                raise SourceError(f"{year} calendar disappeared: {err}") from err
            elif not absent and (year == now.year or has_events):
                raise
            # Before a site opens next season it answers in many ways. This season goes on.
            if not absent:
                notes.append(f"{key}: {year} not readable ({err})")
            missing_years.append(year)
        years.append(year)
    # A race never seen before is always read, whatever the scope.
    unread = [s for s, e in official.items() if e is None and s not in stored]
    if unread:
        for year in (now.year, now.year + 1):
            try:
                fresh = sources.READERS[key](key, year, set(unread))
            except NotPublished:
                continue
            official.update({
                s: e for s, e in fresh.items()
                if s in unread and e
            })
        official = {s: e for s, e in official.items() if e is not None or s in stored}
    checks = read_others(key, official, stored, now, years, notes)
    if key in others.NO_OFFICIAL:
        if "motorsportscalendar" in checks:
            others.lead(key, official, checks["motorsportscalendar"], now.date(), notes)
        elif wiki_error:
            raise wiki_error
    if not any(e is None or e["end_date"] >= today for e in official.values()):
        notes.append(f"{key}: {missing_years[-1] if missing_years else now.year} calendar not published yet")
    second = None
    limit = (now + timedelta(days=engine.SECOND_SOURCE_DAYS)).date().isoformat()
    if any(e and today <= e["end_date"] and e["start_date"] <= limit for e in official.values()):
        try:
            second = sources.read_second(key)
        except SourceError as err:
            notes.append(f"{key}: second source unavailable ({err})")
    if full and key in sources.FIA:
        notes += fia_check(key, now, official, stored)
    return official, second, checks, notes


def stored_base(stored: dict, year: int, today: str) -> dict:
    """Stored events of a season as a source would list them, without borrowed times."""
    base = {}
    for slug, event in stored.items():
        if event["start_date"][:4] != str(year) or event["end_date"] < today:
            continue
        row = {k: copy.deepcopy(event[k]) for k in (*engine.PUBLIC_FIELDS, "tz")}
        row["origin"] = event.get("origin", "wikipedia")
        if event.get("provisional"):
            row["sessions"] = {}
        if event.get("race_minutes"):
            row["race_minutes"] = event["race_minutes"]
        if event.get("auto_round"):
            row["round"] = None
        base[slug] = row
    return base


def read_others(
    key: str, official: dict, stored: dict, now: datetime, years: list[int], notes: list[str],
) -> dict[str, list[dict]]:
    """The unofficial calendars that cover a series. One that is down is left out."""
    today = now.date()
    ahead = sorted(
        (e for e in ((v or stored.get(s)) for s, v in official.items()) if e and e["end_date"] >= today.isoformat()),
        key=lambda e: e["start_date"],
    )
    soon = (today + timedelta(days=others.CHECK_DAYS)).isoformat()
    later = (today + timedelta(days=others.FILL_DAYS)).isoformat()
    wanted = [
        e for e in ahead[: engine.EVENTS_PUBLISHED + 1]
        if e["start_date"] <= soon
        or (e["start_date"] <= later and (not e["sessions"] or e.get("provisional")))
    ]
    found: dict[str, list[dict]] = {}
    for source, covered, read in (
        ("motorsportscalendar", others.MSC,
         lambda y: others.read_msc(key, y, [e for e in wanted if e["start_date"][:4] == str(y)])),
        ("espn", others.ESPN, lambda y: others.read_espn(key, y)),
    ):
        if key not in covered:
            continue
        known = {int(e["start_date"][:4]) for e in ahead}
        wanted_years = known | set(years) if key in others.NO_OFFICIAL else known
        items: list[dict] = []
        try:
            for year in sorted(wanted_years):
                try:
                    items += read(year)
                except SourceError:
                    if year in known:
                        raise  # otherwise simply not there yet
            found[source] = items
        except (SourceError, ValueError, KeyError, TypeError) as err:
            notes.append(f"{key}: {source} unavailable ({err})")
    return {source: items for source, items in found.items() if items}


def fia_check(key: str, now: datetime, official: dict, stored: dict) -> list[str]:
    """Compare race weekends with the FIA's calendar. Reports; changes nothing."""
    try:
        rows = sources.read_fia(key, now.year)
    except SourceError as err:
        return [f"{key}: FIA calendar for {now.year} not usable ({err})"]
    notes = []
    for slug, event in official.items():
        event = event or stored.get(slug)
        if not event or event["start_date"][:4] != str(now.year):
            continue
        hit = [r for r in rows if r["start_date"] <= event["end_date"] and r["end_date"] >= event["start_date"]]
        if not hit:
            notes.append(f"{key} {event['name']}: the FIA lists no event on these dates")
        elif all(r["cancelled"] for r in hit):
            notes.append(f"{key} {event['name']}: the FIA marks it cancelled")
    return notes


def build(current: dict, state: dict, now: datetime, log: list[str]) -> dict:
    """The new schedule file. A series the validator rejects keeps its old events."""
    today = now.date()
    result = copy.deepcopy(current)
    for key, series in result["series"].items():
        kept = [e for e in series["events"] if e["end_date"] >= today.isoformat()]
        if key not in sources.READERS or not state["series"].get(key, {}).get("events"):
            series["events"] = kept
            continue
        series["events"] = engine.upcoming(state["series"][key]["events"], today, key)
        errors, _ = validate_schedule(result, today=today)
        errors = [e for e in errors if e.startswith(key)]
        if errors:
            log.append(f"{key}: validator refused the new data, kept the old ({errors[0]})")
            series["events"] = kept
    if result["series"] != current["series"]:
        result["version"] = engine.next_version(current.get("version", ""), today)
        result["last_updated"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    return result


def dump(path: Path, data: dict) -> None:
    """Write JSON with LF endings, through a temporary file."""
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    os.replace(temporary, path)


def run(schedule: dict, state: dict, now: datetime, full: bool) -> tuple[dict, list[str], bool]:
    """One update. Returns the new schedule, the report and whether to raise an alarm."""
    log: list[str] = []
    alarm = False
    state.setdefault("series", {})
    for key in sources.READERS:
        state["series"].setdefault(key, {"events": {}})

    def attempt(key: str):
        try:
            return key, read_series(key, state["series"][key], now, full), None
        except Exception as err:  # noqa: BLE001 - one bad site must not stop the rest
            return key, None, f"{type(err).__name__}: {err}"

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(attempt, sources.READERS))
    today = now.date()
    for key, data, error in results:
        entry = state["series"][key]
        if data:
            official, second, checks, notes = data
            log += notes
            snapshot = copy.deepcopy(entry)
            try:
                if key in engine.SUPPORT_SERIES:  # F1 comes first in READERS
                    f1 = state["series"]["f1"]["events"]
                    engine.hold_off_f1(key, official, entry["events"], f1, today, log)
                engine.merge_series(key, entry, official, second, now, log, checks)
                entry["failing_since"] = None
            except Exception as err:  # noqa: BLE001
                state["series"][key] = entry = snapshot
                error = f"{type(err).__name__}: {err}"
        if error:
            entry["failing_since"] = entry.get("failing_since") or today.isoformat()
            log.append(f"{key}: could not be read, old data kept ({error})")
            since = datetime.fromisoformat(entry["failing_since"]).date()
            alarm |= (today - since).days >= ALARM_DAYS
        alarm |= engine.new_alerts(key, state["series"][key]["events"], now, log)
    engine.cross_check(state, log)
    # GitHub stops schedules in repositories with no commits for 60 days.
    beat = state.get("heartbeat")
    if not beat or (today - datetime.fromisoformat(beat).date()).days >= HEARTBEAT_DAYS:
        state["heartbeat"] = today.isoformat()
    return build(schedule, state, now, log), log, alarm


def main() -> int:
    """Command line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--full", action="store_true", help="re-read the whole season")
    parser.add_argument("--dry-run", action="store_true", help="write nothing")
    args = parser.parse_args()
    now = datetime.now(timezone.utc).replace(microsecond=0)
    schedule = json.loads(SCHEDULE.read_text(encoding="utf-8"))
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    new, log, alarm = run(schedule, state, now, args.full)

    errors, _ = validate_schedule(new, today=now.date())
    if errors:
        log.append(f"NOT WRITTEN, the validator found {len(errors)} errors: {errors[0]}")
        alarm = True
    elif not args.dry_run:
        dump(STATE, state)
        if new != schedule:
            dump(SCHEDULE, new)
    changed = new != schedule and not errors
    report = "\n".join(
        [f"Calendar {'changed, version ' + new['version'] if changed else 'unchanged'}"]
        + [f"- {line}" for line in log]
    )
    print(report)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as handle:
            handle.write(report + "\n")
    return 1 if alarm else 0


if __name__ == "__main__":
    raise SystemExit(main())
