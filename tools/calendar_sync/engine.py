"""Decides what to believe, and builds the published file.

`state` is the whole season per series, kept in the repository between runs:

    {"series": {key: {"events": {slug: event}, "failing_since": day | None}},
     "heartbeat": day}

An event in the state may also carry `pending` (a different version seen once),
`missing` (days it was absent from the official list), `status` and `provisional`
(the unofficial source its times come from).
"""
from __future__ import annotations

import copy
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import lengths, others as unofficial
from .common import parse_iso

EVENTS_PUBLISHED = 3
CONFIRM_AFTER = timedelta(hours=2)
MISSING_DAYS = 3
SECOND_SOURCE_DAYS = 14  # further out it carries last year's times as placeholders
PUBLIC_FIELDS = (
    "round", "name", "track", "location", "flag", "start_date", "end_date", "sessions",
)
SUPPORT_SERIES = ("f2", "f3")  # race only on F1 weekends
MAIN_RACES = unofficial.MAIN_RACES


def check_event(event: dict) -> list[str]:
    """Reasons an event cannot be right. An empty list means it is plausible."""
    problems = []
    first, last = (date.fromisoformat(event[f]) for f in ("start_date", "end_date"))
    if first > last:
        problems.append("ends before it starts")
    if (last - first).days > 21:
        problems.append("lasts more than three weeks")
    zone = ZoneInfo(event["tz"]) if event.get("tz") else None
    race_start = None
    for key, session in event["sessions"].items():
        start = parse_iso(session["start"])
        if session["end"] and parse_iso(session["end"]) <= start:
            problems.append(f"{key} ends before it starts")
        if zone:
            local = start.astimezone(zone)
            if not first <= local.date() <= last:
                problems.append(f"{key} is outside the race weekend")
            if local.hour < 6:
                problems.append(f"{key} starts at {local:%H:%M} at the track")
        if key in MAIN_RACES:
            race_start = start
    if race_start:
        for key, session in event["sessions"].items():
            if key not in MAIN_RACES and parse_iso(session["start"]) >= race_start:
                problems.append(f"{key} is after the race")
    spans = sorted(
        (parse_iso(s["start"]), parse_iso(s["end"]) if s["end"] else None, k)
        for k, s in event["sessions"].items()
    ) if len({s["start"] for s in event["sessions"].values()}) == len(event["sessions"]) else None
    if spans is None:
        problems.append("two sessions start at the same moment")
    else:
        for (_, end, a), (start, _, b) in zip(spans, spans[1:]):
            if end and start < end:
                problems.append(f"{a} and {b} overlap")
    return problems


def _core(event: dict) -> dict:
    return {k: event[k] for k in PUBLIC_FIELDS}


def _only_adds(old: dict, new: dict) -> bool:
    """True when nothing already published changes, apart from a widened weekend."""
    kept = all(new["sessions"].get(k) == v for k, v in old["sessions"].items())
    return (
        kept
        and new["start_date"] <= old["start_date"]
        and new["end_date"] >= old["end_date"]
        and all(new[k] == old[k] for k in ("round", "track"))
    )


_race = unofficial.main_race


def second_agrees(event: dict, second: set | None) -> bool | None:
    """Whether the second source has a race at this moment. None: cannot tell."""
    race = _race(event)
    if not second or not race:
        return None
    moment = parse_iso(race)
    return (moment.month, moment.day, moment.hour, moment.minute) in second


def _choose_origin(key: str, stored: dict, official: dict, today: date, log: list[str]) -> None:
    """F2 and F3 start a season on Wikipedia's dates, then move to their own site for good."""
    read = {(e["start_date"][:4], e.get("origin")) for e in official.values() if e}
    for year in {y for y, _ in read}:
        held = {
            s: e for s, e in stored.items()
            if e["start_date"][:4] == year and e["end_date"] >= today.isoformat()
        }
        if (year, None) in read:
            early = [s for s, e in held.items() if e.get("origin")]
            for slug in early:
                del stored[slug]
            if early:
                log.append(f"{key}: {year} is now read from the official site")
        elif any(not e.get("origin") for e in held.values()):
            raise ValueError(f"the official site no longer shows {year}; its calendar is kept")


def _with_f1(event: dict, f1: dict) -> bool | None:
    """Whether an F2 or F3 round falls on an F1 weekend. None: F1's season is not known."""
    season = [e for e in f1.values() if e["start_date"][:4] == event["start_date"][:4]]
    if not season:
        return None
    return any(e["start_date"] <= event["start_date"] and event["end_date"] <= e["end_date"] for e in season)


def hold_off_f1(key: str, official: dict, stored: dict, f1: dict, today: date, log: list[str]) -> None:
    """F2 and F3 only race on F1 weekends, though not on all of them.

    A Wikipedia date that breaks this is not used. The series' own site is believed,
    but the difference is reported.
    """
    for slug, event in list(official.items()):
        if not event or event["end_date"] < today.isoformat() or _with_f1(event, f1) is not False:
            continue
        if event.get("origin"):
            log.append(f"{key} {event['name']}: not accepted, {event['start_date']} is not an F1 weekend")
            if slug in stored:
                official[slug] = None
            else:
                del official[slug]
        else:
            log.append(f"{key} {event['name']}: {event['start_date']} is not an F1 weekend, please check")


def fill_gap(key: str, event: dict, old: dict | None, others: dict[str, list[dict]], today: date) -> None:
    """Give an event without official times those of another source, marked provisional.

    When that source is down, times taken from it earlier stay.
    """
    if event["sessions"]:
        return
    held = (old or {}).get("provisional")
    offers = []
    for source in unofficial.ORDER:
        if source in others:
            found = unofficial.stand_in(key, event, others[source], today)
        elif source == held and old["start_date"] <= event["end_date"] and old["end_date"] >= event["start_date"]:
            found = {k: old[k] for k in ("sessions", "start_date", "end_date", "tz")}
        else:
            found = None
        if found and not check_event({**event, **found}):
            offers.append((source, found))
    if offers:
        source, found = unofficial.choose(offers)
        event.update(found, provisional=source)


def merge_series(
    key: str, state: dict, official: dict, second: set | None, now: datetime, log: list[str],
    others: dict[str, list[dict]] | None = None,
) -> None:
    """Fold a successful read of the official source into the state."""
    others = others or {}
    stored: dict = state.setdefault("events", {})
    today = now.date()
    listed = set(official)

    if key in SUPPORT_SERIES:
        _choose_origin(key, stored, official, today, log)

    future = [s for s, e in stored.items() if e["end_date"] >= today.isoformat()]
    if future and len([s for s in future if s in listed]) < len(future) / 2:
        log.append(f"{key}: the official list lost most races; treated as a broken page")
        raise ValueError("official list lost most races")

    for slug, event in official.items():
        old = stored.get(slug)
        if old:
            old.pop("missing", None)
        if event is None:
            continue
        label = f"{key} {event['name']}"
        if event.pop("cancelled", False):
            if old is None:
                continue
            if _confirmed(old, "cancelled", now):
                log.append(f"{label}: cancelled")
                del stored[slug]
            continue
        event["auto_round"] = event["round"] is None
        if event["auto_round"]:
            event["round"] = old["round"] if old else 0
        past = event["end_date"] < today.isoformat()
        if not past:
            fill_gap(key, event, old, others, today)
        problems = check_event(event)
        if problems:
            log.append(f"{label}: not accepted ({'; '.join(problems)})")
            continue
        soon = event["start_date"] <= (today + timedelta(days=SECOND_SOURCE_DAYS)).isoformat()
        agrees = second_agrees(event, second) if soon and not past else None
        verdict, why = (None, "") if past else unofficial.judge(key, event, others, today)
        if agrees and verdict != "confirmed":
            verdict, why = "confirmed", ""
        elif agrees is False and verdict is None:
            verdict, why = "to_check", "lightsouts has another race time"
        agrees = soon and verdict == "confirmed"
        event["status"] = verdict
        event["why"] = why
        if old is None:
            stored[slug] = event
            log.append(f"{label}: added")
        elif _core(old) == _core(event):
            old.pop("pending", None)
            for field in ("status", "why", "tz", "provisional", "race_minutes"):
                old.pop(field, None)
                if field in event:
                    old[field] = event[field]
        elif (
            _only_adds(old, event)
            or (old.get("provisional") and event["sessions"] and not event.get("provisional"))
            or (agrees and _race(event) != _race(old))
            or _confirmed(old, _core(event), now)
        ):
            log.append(f"{label}: {describe(old, event)}")
            if old.get("alerted"):
                event["alerted"] = old["alerted"]
            stored[slug] = event
        else:
            log.append(f"{label}: change seen, waiting for a second look ({describe(old, event)})")
        if verdict == "to_check":
            log.append(f"{label}: TO CHECK, {why}")

    for slug in [s for s in stored if s not in listed]:
        event = stored[slug]
        if event["end_date"] < today.isoformat():
            continue
        days = event.setdefault("missing", [])
        if today.isoformat() not in days:
            days.append(today.isoformat())
        if len(days) >= MISSING_DAYS:
            log.append(f"{key} {event['name']}: removed, gone from the official list")
            del stored[slug]
        else:
            log.append(f"{key} {event['name']}: missing from the official list, kept for now")

    for slug in [s for s in stored if "-extra-" in s and s not in listed]:
        del stored[slug]  # now listed under its own round, or gone

    # This year's past races stay: rounds are counted from the first one.
    for slug in [s for s, e in stored.items() if e["end_date"] < f"{today.year}-01-01"]:
        del stored[slug]
    number_rounds(stored)


def new_alerts(key: str, events: dict, now: datetime, log: list[str]) -> bool:
    """Whether a race of the next two weeks is newly in doubt, on two reads hours apart."""
    alert = False
    limit = (now.date() + timedelta(days=SECOND_SOURCE_DAYS)).isoformat()
    for event in events.values():
        near = now.date().isoformat() <= event["end_date"] and event["start_date"] <= limit
        if event.get("status") != "to_check" or not near:
            event.pop("alerted", None)
            continue
        seen = event.setdefault("alerted", {"since": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "sent": False})
        if not seen["sent"] and now - parse_iso(seen["since"]) >= CONFIRM_AFTER:
            seen["sent"] = alert = True
            log.append(f"ALERT {key} {event['name']}: {event['why']}")
    return alert


def _confirmed(old: dict, value, now: datetime) -> bool:
    """True once the same new value has been seen on two reads hours apart."""
    pending = old.get("pending")
    if pending and pending["value"] == value:
        return now - parse_iso(pending["since"]) >= CONFIRM_AFTER
    old["pending"] = {"value": copy.deepcopy(value), "since": now.strftime("%Y-%m-%dT%H:%M:%SZ")}
    return False


def number_rounds(events: dict) -> None:
    """Number rounds by date where the site gives no number."""
    for season in {e["start_date"][:4] for e in events.values()}:
        unnumbered = sorted(
            (e for e in events.values() if e["start_date"][:4] == season and e["auto_round"]),
            key=lambda e: (e["end_date"], e["start_date"]),
        )
        for index, event in enumerate(unnumbered, 1):
            event["round"] = index


def describe(old: dict, new: dict) -> str:
    """What differs between two versions of an event, for the run report."""
    parts = []
    if (old["start_date"], old["end_date"]) != (new["start_date"], new["end_date"]):
        parts.append(f"dates {old['start_date']}..{old['end_date']} -> {new['start_date']}..{new['end_date']}")
    for key in {**old["sessions"], **new["sessions"]}:
        a, b = (e["sessions"].get(key, {}).get("start", "none") for e in (old, new))
        if a != b:
            parts.append(f"{key} {a} -> {b}")
    return ", ".join(parts) or "details changed"


def cross_check(state: dict, log: list[str]) -> None:
    """Report sessions of series sharing a weekend that claim the track at the same time."""
    for group in (("f1", "f2", "f3"), ("motogp", "moto2", "moto3")):
        _cross_check_group(group, state, log)


def _cross_check_group(group: tuple[str, ...], state: dict, log: list[str]) -> None:
    spans = []
    for key in group:
        for event in state["series"].get(key, {}).get("events", {}).values():
            for name, session in event["sessions"].items():
                if session["end"]:
                    spans.append((session["start"], session["end"], f"{key} {event['name']} {name}"))
    spans.sort()
    for (_, end, a), (start, _, b) in zip(spans, spans[1:]):
        if start < end:
            log.append(f"overlap at the track: {a} and {b}")


def upcoming(events: dict, today: date, series: str = "") -> list[dict]:
    """The next few events in the shape the integration reads."""
    rows = sorted(
        (e for e in events.values() if e["end_date"] >= today.isoformat()),
        key=lambda e: (e["start_date"], e["end_date"]),
    )
    result = []
    for event in rows[:EVENTS_PUBLISHED]:
        row = _core(event)
        status = "to_check" if event.get("status") == "to_check" else (
            "provisional" if event.get("provisional") or event.get("origin") == "motorsportscalendar"
            else event.get("status"))
        if status:
            row["status"] = status
        window = lengths.live_window(series, event)
        if window:
            row["live_window"] = window
        sessions = lengths.with_ends(series, event)
        row["sessions"] = dict(sorted(sessions.items(), key=lambda kv: kv[1]["start"]))
        result.append(row)
    return result


def next_version(current: str, today: date) -> str:
    """YYYY.M.D.N, counting up within a day."""
    stem = f"{today.year}.{today.month}.{today.day}"
    match = re.fullmatch(re.escape(stem) + r"\.(\d+)", current or "")
    return f"{stem}.{int(match[1]) + 1 if match else 1}"
