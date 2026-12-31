"""Unofficial calendars: a check on the official data, and a stand-in where there is none.

An official time is never replaced. ESPN and motorsportscalendar.com each give a list of
items: {"name", "days": [first, last], "race": instant | None, "sessions": {...}}.
"""
from __future__ import annotations

import html
import json
import re
import unicodedata
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .common import UTC, SourceError, fetch, iso, parse_iso, venue

ESPN = {"f1": "f1", "indycar": "irl", "nascar": "nascar-premier"}
MSC = {
    "f1": "f1", "wec": "wec", "elms": "elms", "indycar": "indycar", "imsa": "imsa",
    "gtwce": "gt-world-challenge-europe", "nascar": "nascar-cup", "wrc": "wrc",
    "motogp": "motogp", "moto2": "moto2", "moto3": "moto3",
}
# Whose times stand in first. motorsport.com belongs between them but refuses scripts.
ORDER = ("motorsportscalendar", "espn")
MSC_HOST = "https://motorsportscalendar.com"
# It reads these series' local times as Paris time, so they check, but never fill.
PARIS_CLOCK = ("wec", "elms")
CHECK_DAYS = 14   # further out, times are often last year's
FILL_DAYS = 60
TOLERANCE = timedelta(minutes=10)  # broadcast start against green flag
MAIN_RACES = ("race", "feature_race")
EASTERN = ZoneInfo("America/New_York")
RALLY_ZONES = {
    "🇲🇨": "Europe/Monaco", "🇸🇪": "Europe/Stockholm", "🇰🇪": "Africa/Nairobi",
    "🇭🇷": "Europe/Zagreb", "🇪🇸": "Atlantic/Canary", "🇵🇹": "Europe/Lisbon",
    "🇯🇵": "Asia/Tokyo", "🇬🇷": "Europe/Athens", "🇮🇹": "Europe/Rome",
    "🇪🇪": "Europe/Tallinn", "🇫🇮": "Europe/Helsinki", "🇺🇸": "America/New_York",
    "🇬🇧": "Europe/London", "🇵🇾": "America/Asuncion", "🇨🇱": "America/Santiago",
    "🇸🇦": "Asia/Riyadh",
}
COMMON_WORDS = set(
    "grand prix gp of the at and rally rallye wrc race hours hour in de round series cup "
    "nascar imsa indycar championship test".split()
)


# --- Reading -----------------------------------------------------------------------

def read_espn(series: str, year: int) -> list[dict]:
    """A season from the feed behind ESPN's schedule pages."""
    url = f"https://site.api.espn.com/apis/site/v2/sports/racing/{ESPN[series]}/scoreboard?dates={year}"
    return parse_espn(fetch(url))


def parse_espn(raw: str) -> list[dict]:
    """One item per race. Midnight Eastern stands for a time that is not known."""
    try:
        events = json.loads(raw)["events"]
        items = []
        for row in events:
            if "duel" in row["name"].lower():
                continue
            held = row["competitions"]
            race = next((c for c in held if (c.get("type") or {}).get("abbreviation") == "Race"), held[-1])
            moment = parse_iso(race["date"])
            local = moment.astimezone(EASTERN)
            known = (local.hour, local.minute) != (0, 0)
            # An evening race in America is already the next day in UTC, and the reverse in Asia.
            days = sorted({local.date().isoformat(), (moment if known else local).date().isoformat()})
            items.append({
                "name": row["name"], "days": [days[0], days[-1]],
                "race": iso(moment) if known else None, "sessions": {},
            })
    except (ValueError, KeyError, IndexError, TypeError) as err:
        raise SourceError(f"espn: feed not recognised ({err!r})") from err
    if not items:
        raise SourceError("espn: no races listed")
    return items


def _msc_page(raw: str) -> dict:
    match = re.search(r'data-page="([^"]+)"', raw)
    try:
        return json.loads(html.unescape(match[1]))["props"]
    except (TypeError, ValueError, KeyError) as err:
        raise SourceError("motorsportscalendar: page not recognised") from err


def read_msc(series: str, year: int, wanted: list[dict]) -> list[dict]:
    """The rest of a season; timetables are opened only for the `wanted` events."""
    items = parse_msc_season(fetch(f"{MSC_HOST}/series/{MSC[series]}/{year}"), year)
    for event in wanted:
        item = find(event, items)
        if item and item["url"].startswith(MSC_HOST + "/event/") and not item["read"]:
            item.update(parse_msc_event(series, fetch(item["url"]), year), read=True)
    return items


def parse_msc_season(raw: str, year: int) -> list[dict]:
    """Season page. It gives the first day only."""
    items = []
    for row in _msc_page(raw).get("upcoming") or []:
        if "duel" in row.get("title", "").lower():  # belongs to the Daytona 500
            continue
        try:
            day = datetime.strptime(f"{row['date']} {year}", "%d %b %Y").date().isoformat()
        except (KeyError, ValueError) as err:
            raise SourceError(f"motorsportscalendar: date not recognised ({err})") from err
        items.append({
            "name": row["title"], "days": [day, day], "race": None, "sessions": {},
            "url": row["href"], "read": False,
        })
    if not items:
        raise SourceError(f"motorsportscalendar: no {year} events listed")
    return items


def _msc_key(name: str) -> str | None:
    name = name.lower()
    match = re.fullmatch(r"(?:free )?practice (\d)", name)
    if match and int(match[1]) <= 5:
        return f"practice{match[1]}"
    return {"practice": "practice", "qualifying": "qualifying", "warm-up": "warmup", "race": "race"}.get(name)


def parse_msc_event(series: str, raw: str, year: int) -> dict:
    """Event page: its days and, where known, its timetable."""
    days: list[str] = []
    sessions: dict[str, dict] = {}
    stages: list[str] = []
    for block in _msc_page(raw).get("sessionDays") or []:
        day = datetime.strptime(f"{block['date']} {year}", "%d %b %Y").date()
        days.append(day.isoformat())
        for row in block["sessions"]:
            if not row.get("startsAt"):
                continue
            start = iso(datetime.fromtimestamp(row["startsAt"] / 1000, UTC))
            if re.fullmatch(r"SS\d+", row["name"]):
                stages.append(start)
            key = "shakedown" if row["name"] == "Shakedown" else _msc_key(row["name"])
            if key:
                sessions.setdefault(key, {"start": start, "end": None})
    if not days:
        raise SourceError("motorsportscalendar: event without days")
    race = sessions.get("race", {}).get("start")
    return {"days": [min(days), max(days)], "race": race, "sessions": sessions, "stages": sorted(stages)}


# --- Matching ----------------------------------------------------------------------

def _words(text: str) -> set[str]:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return {w for w in re.findall(r"[a-z]{3,}", plain)} - COMMON_WORDS


def _gap(event: dict, item: dict) -> int:
    """Days between an event and an item. 0 when they touch; a source may start early."""
    first, last = (date.fromisoformat(event[f]) for f in ("start_date", "end_date"))
    begin, end = (date.fromisoformat(d) for d in item["days"])
    return max((first - end).days, (begin - last).days, 0)


def find(event: dict, items: list[dict]) -> dict | None:
    """The item for this event: on its dates (4 days early at most), or a moved namesake."""
    last = event["end_date"]
    here = [i for i in items if _gap(event, i) <= 4 and i["days"][0] <= last]
    if here:
        # The latest start: two events in consecutive weeks must not be confused.
        named = [i for i in here if _words(event["name"]) & _words(i["name"])]
        return max(named or here, key=lambda i: i["days"][1])
    named = [
        i for i in items
        if _gap(event, i) <= 60 and _words(event["name"]) & _words(i["name"])
    ]
    return min(named, key=lambda i: _gap(event, i), default=None)


def main_race(event: dict) -> str | None:
    """The start of the race that decides the weekend."""
    return next((event["sessions"][k]["start"] for k in MAIN_RACES if k in event["sessions"]), None)


# --- Checking ----------------------------------------------------------------------

def opinion(series: str, event: dict, source: str, items: list[dict], today: date) -> tuple[bool | None, str]:
    """What a source makes of an event: agrees, disagrees or cannot tell, and why."""
    race = main_race(event)
    item = find(event, items)
    if item is None:
        return False, f"{source} has no such race on {event['start_date']}..{event['end_date']}"
    begins_early = 4 if source == "motorsportscalendar" else 0
    if _gap(event, item) > begins_early or item["days"][0] > event["end_date"]:
        return False, f"{source} has it on {item['days'][0]}"
    if not race or not item["race"]:
        return (None if race else True), "dates"
    ours, theirs = parse_iso(race), parse_iso(item["race"])
    same = abs(ours - theirs) <= TOLERANCE
    if not same and series in PARIS_CLOCK and event.get("tz"):
        clock = theirs.astimezone(ZoneInfo("Europe/Paris")).replace(tzinfo=None)
        same = abs(ours.astimezone(ZoneInfo(event["tz"])).replace(tzinfo=None) - clock) <= TOLERANCE
    if same:
        return True, "race time"
    near = event["start_date"] <= (today + timedelta(days=CHECK_DAYS)).isoformat()
    return (False if near else None), f"race {race}, {source} says {item['race']}"


def judge(series: str, event: dict, others: dict[str, list[dict]], today: date) -> tuple[str | None, str]:
    """`confirmed`, `to_check` or None when no other source can tell. One backer is enough."""
    views = [opinion(series, event, source, items, today) for source, items in others.items()]
    if any(ok for ok, _ in views):
        return "confirmed", ""
    against = [why for ok, why in views if ok is False]
    # One source knowing the race on these dates outweighs another that has it elsewhere.
    if any(ok is None and why == "dates" for ok, why in views):
        against = [why for why in against if why.startswith("race ")]
    return ("to_check", "; ".join(against)) if against else (None, "")


# --- Filling gaps ------------------------------------------------------------------

def _zone(series: str, event: dict) -> str | None:
    if series == "wrc":
        return RALLY_ZONES.get(event["flag"])
    place = venue(re.sub(r"[^a-z0-9]+", "-", event['track'].lower()))
    return place[3] if place else event.get("tz")


def _rally(item: dict, zone: ZoneInfo) -> dict[str, dict]:
    """Shakedown, the first stage of up to three days, and the closing Power Stage."""
    by_day: dict[date, str] = {}
    for start in item["stages"]:
        by_day.setdefault(parse_iso(start).astimezone(zone).date(), start)
    if len(item["stages"]) < 8 or not 3 <= len(by_day) <= 4:
        return {}  # incomplete, or not a format we know
    sessions = {k: v for k, v in item["sessions"].items() if k == "shakedown"}
    for number, start in enumerate(sorted(by_day.values())[:3], 1):
        sessions[f"day{number}"] = {"start": start, "end": None}
    sessions["power_stage"] = {"start": item["stages"][-1], "end": None}
    return sessions


def stand_in(series: str, event: dict, items: list[dict], today: date) -> dict | None:
    """Sessions and dates for an event whose official source gives no times."""
    if series in PARIS_CLOCK or event["sessions"]:
        return None
    if event["start_date"] > (today + timedelta(days=FILL_DAYS)).isoformat():
        return None
    item, name = find(event, items), _zone(series, event)
    if not item or not name:
        return None
    zone = ZoneInfo(name)
    if series == "wrc":
        sessions = _rally(item, zone) if item.get("stages") else {}
    elif item["race"]:
        sessions = item["sessions"]
        # For NASCAR it lists Daytona qualifying during the Duels: only the race is taken.
        if series == "nascar" or not sessions:
            sessions = {"race": {"start": item["race"], "end": None}}
        # A race outside these hours is more often a placeholder or a zone mistake.
        if not 10 <= parse_iso(item["race"]).astimezone(zone).hour < 23:
            return None
        # An official date names the race day; a time on another day is another race's.
        race_day = parse_iso(item["race"]).astimezone(zone).date().isoformat()
        if event.get("origin") != "wikipedia" and race_day != event["end_date"]:
            return None
    else:
        sessions = {}
    if not sessions:
        return None
    days = sorted(parse_iso(s["start"]).astimezone(zone).date().isoformat() for s in sessions.values())
    first, last = event["start_date"], event["end_date"]
    if first <= days[-1] <= last:
        first = min(first, days[0])
    elif event.get("origin") == "wikipedia":  # the least trusted source gives way
        length = date.fromisoformat(last) - date.fromisoformat(first) if series == "imsa" else timedelta(0)
        first, last = days[0], (date.fromisoformat(days[-1]) + length).isoformat()
    else:
        return None
    return {"sessions": sessions, "start_date": first, "end_date": last, "tz": name}
