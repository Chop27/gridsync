"""Session ends the sources do not give, added when the calendar is published.

A source's own end always wins. Practice and timed races run to a fixed length, so the
usual length is used and marked `estimated`. Where red flags stop the clock there is no
fixed end: races over a distance, IndyCar practice and most qualifying stay open. A rally is on
from its first day to its last, see `live_window`.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .common import iso, parse_iso
from .others import RALLY_ZONES

# Minutes. From official 2026 and 2027 timetables and rules, unless noted.
USUAL = {
    "f1": {"practice1": 60, "practice2": 60, "practice3": 60},
    "f2": {"free_practice": 45},
    "f3": {"free_practice": 45},
    "motogp": {"practice1": 45, "practice2": 30, "practice3": 20},
    "moto2": {"practice1": 40, "practice2": 40, "practice3": 30},
    "moto3": {"practice1": 35, "practice2": 35, "practice3": 30},
    "wec": {"practice1": 90, "practice2": 90, "practice3": 60},
    "elms": {"practice1": 90, "practice2": 90, "qualifying": 81, "race": 240},
    "nascar": {"practice": 50, "practice1": 50, "practice2": 50},
    "gtwce": {"race": 180, "race1": 60, "race2": 60},
    "nls": {"qualifying": 90, "race": 240},
}
# Le Mans. Not checked against an official timetable yet.
LE_MANS = {"practice1": 180, "practice2": 120, "practice3": 180, "practice4": 60, "warmup": 15}
NUMBERS = {"six": 6, "ten": 10, "twelve": 12}


def _race_minutes(series: str, event: dict) -> int | None:
    """Length of a timed race, None when it is run over a distance."""
    if event.get("race_minutes"):
        return event["race_minutes"]
    if series not in ("wec", "elms", "imsa", "gtwce", "nls"):
        return None
    name = event["name"].lower()
    hours = re.search(r"\b(\d{1,2}|six|ten|twelve) ?(?:hours?|h)\b", name)
    if hours:
        return 60 * int(NUMBERS.get(hours[1], hours[1]))
    if "1812" in name:  # planned as a ten-hour race
        return 600
    if series == "gtwce" and "paul ricard" in event["track"].lower():
        return 360
    return USUAL.get(series, {}).get("race")


def _minutes(series: str, key: str, event: dict) -> int | None:
    if key == "race":
        return _race_minutes(series, event)
    table = USUAL.get(series, {})
    if series == "wec" and "le mans" in event["name"].lower() and "24" in event["name"]:
        table = LE_MANS
    return table.get(key)


def live_window(series: str, event: dict) -> dict[str, str] | None:
    """When a rally counts as live: 00:00 on the first day to 23:59 on the last, in its own country."""
    if series != "wrc":
        return None
    zone = event.get("tz") or RALLY_ZONES.get(event["flag"])
    if not zone:
        return None
    first = datetime.combine(date.fromisoformat(event["start_date"]), time(0, 0), ZoneInfo(zone))
    last = datetime.combine(date.fromisoformat(event["end_date"]), time(23, 59), ZoneInfo(zone))
    return {"start": iso(first), "end": iso(last)}


def with_ends(series: str, event: dict) -> dict[str, dict]:
    """The sessions to publish. The event itself is not changed."""
    ordered = sorted(event["sessions"].items(), key=lambda kv: kv[1]["start"])
    result = {}
    for index, (key, session) in enumerate(ordered):
        result[key] = dict(session)
        minutes = None if session["end"] else _minutes(series, key, event)
        if not minutes:
            continue
        end = parse_iso(session["start"]) + timedelta(minutes=minutes)
        if index + 1 < len(ordered):  # never into the next session
            end = min(end, parse_iso(ordered[index + 1][1]["start"]))
        if end > parse_iso(session["start"]):
            result[key] |= {"end": iso(end), "estimated": True}
    return result
