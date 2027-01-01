"""One reader per official site.

Every reader returns {slug: event}. An event carries the schedule-file fields plus
`tz` (IANA zone or None) and may carry `cancelled`. `only` limits which event pages
are opened: a slug outside it comes back as None, meaning "listed, not read".
Session `end` is set only where the length is fixed, as tools/CLAUDE.md requires.
"""
from __future__ import annotations

import html
import json
import re
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, available_timezones

from .common import (
    UTC, NotPublished, SourceError, fetch, flag, iso, month, page_text, venue,
)

Events = dict[str, "dict | None"]


def _wanted(slug: str, only: set[str] | None) -> bool:
    return only is None or slug in only


# --- Formula 1, 2 and 3: same site software -------------------------------------

F_HOSTS = {
    "f1": "https://www.formula1.com",
    "f2": "https://www.fiaformula2.com",
    "f3": "https://www.fiaformula3.com",
}


def read_formula(series: str, year: int, only: set[str] | None = None) -> Events:
    """F1, F2 or F3."""
    base = f"{F_HOSTS[series]}/en/racing/{year}"
    try:
        index = fetch(base)
    except SourceError as err:
        raise NotPublished(str(err)) from err
    slugs = [
        s for s in dict.fromkeys(re.findall(rf"/en/racing/{year}/([a-z0-9-]+)", index))
        if "test" not in s
    ]
    if not slugs:
        raise NotPublished(f"{base}: no rounds listed")
    events: Events = {}
    for slug in slugs:
        events[slug] = (
            parse_formula(series, fetch(f"{base}/{slug}"), slug)
            if _wanted(slug, only) else None
        )
    return events


def _formula_key(series: str, session: dict, race_no: int) -> str | None:
    kind = session["description"].lower()
    if series == "f1":
        return {
            "practice 1": "practice1", "practice 2": "practice2",
            "practice 3": "practice3", "sprint qualifying": "sprint_qualifying",
            "sprint shootout": "sprint_qualifying", "sprint": "sprint",
            "sprint race": "sprint", "qualifying": "qualifying", "race": "race",
        }.get(kind)
    if "practice" in kind:
        return "free_practice"
    if "qualifying" in kind:
        return "qualifying"
    if "race" in kind or "race" in session.get("sessionType", "").lower():
        return "sprint_race" if race_no == 0 else "feature_race"
    return None


def parse_formula(series: str, raw: str, slug: str) -> dict:
    """Read the session data embedded in a round's page.

    The page carries each session twice: as track-local time with a zone name, and
    as a UTC instant for search engines. Both must describe the same moment.
    """
    decoded = raw.replace('\\\\"', '"').replace('\\"', '"')
    start = decoded.find('"race":{"meetingSessions":[')
    if start < 0:
        start = decoded.find('"meetingSessions":[')
    if start < 0:
        raise SourceError(f"{series}/{slug}: no session data on the page")
    try:
        sessions, _ = json.JSONDecoder(strict=False).raw_decode(
            decoded, decoded.index("[", start)
        )
    except ValueError as err:
        raise SourceError(f"{series}/{slug}: session data unreadable ({err})") from err

    public = set(re.findall(r'"startDate":"(\d{4}-\d\d-\d\dT\d\d:\d\d)', decoded))
    found: dict[str, dict] = {}
    zone = None
    days: list[date] = []
    races = 0
    for session in sorted(sessions, key=lambda s: s.get("startTime") or "9"):
        if not session.get("startTime"):
            continue
        zone = session["timezone"]
        local = datetime.fromisoformat(session["startTime"]).replace(tzinfo=ZoneInfo(zone))
        stated = datetime.fromisoformat(session["startTime"] + session["gmtOffset"])
        if local.astimezone(UTC) != stated.astimezone(UTC):
            raise SourceError(f"{series}/{slug}: offset does not match {zone}")
        if public and stated.astimezone(UTC).strftime("%Y-%m-%dT%H:%M") not in public:
            raise SourceError(f"{series}/{slug}: page gives two different times")
        days.append(local.date())
        # A session still to be confirmed is published at midnight.
        if (local.hour, local.minute) == (0, 0):
            continue
        key = _formula_key(series, session, races)
        if key is None:
            raise SourceError(f"{series}/{slug}: unknown session {session['description']!r}")
        races += key.endswith("race") and series != "f1"
        fixed = "race" not in key and key != "sprint"
        end = None
        if fixed and session.get("endTime"):
            finish = datetime.fromisoformat(session["endTime"] + session["gmtOffset"])
            # Seen on the site: an end equal to the start. Unknown beats wrong.
            end = iso(finish) if finish > stated else None
        if key in found:  # F3 qualifying runs in two groups
            found[key]["end"] = max(found[key]["end"] or "", end or "") or None
        else:
            found[key] = {"start": iso(stated), "end": end}

    def field(name: str) -> str:
        match = re.search(rf'"{name}":"([^"]+)"', decoded[start:]) or re.search(
            rf'"{name}":"([^"]+)"', decoded)
        return html.unescape(match[1]) if match else ""

    if not days:
        match = re.search(r'"startDate":"(\d{4}-\d\d-\d\d)[^"]*","endDate":"(\d{4}-\d\d-\d\d)', decoded)
        if not match:
            raise SourceError(f"{series}/{slug}: no dates")
        days = [date.fromisoformat(match[1]), date.fromisoformat(match[2])]
    number = field("meetingNumber") if series == "f1" else ""
    town = field("meetingLocation") or slug.replace("-", " ").title()
    country = field("meetingCountryName")
    title = field("meetingName") if series == "f1" else f"{town} {series.upper()}"
    return {
        "round": int(number) if number.isdigit() else None,
        "name": title or slug.replace("-", " ").title(),
        "track": field("circuitOfficialName") or town,
        "location": f"{town}, {country}" if country and country != town else town,
        "flag": flag(country),
        "start_date": min(days).isoformat(),
        "end_date": max(days).isoformat(),
        "sessions": found,
        "tz": zone,
        "cancelled": bool(re.search(r'"eventStatus":"[^"]*EventCancelled', decoded)),
    }


# --- WEC and ELMS: same site software -------------------------------------------

ACO_HOSTS = {
    "wec": "https://www.fiawec.com",
    "elms": "https://www.europeanlemansseries.com",
}
ACO_ROW = re.compile(
    r'fw-extrabold fs-5[^"]*">\s*([A-Z][a-z]+) (\d+)<sup>'
    r'|<div class="fw-bold lh-sm[^"]*">([^<]+)</div>\s*<div[^>]*>\s*'
    r'(?:<span[^>]*data-local="([^"]*)"[^>]*data-timestamp="(\d+)")?'
)


def read_aco(series: str, year: int, only: set[str] | None = None) -> Events:
    """WEC or ELMS."""
    base = ACO_HOSTS[series]
    index = fetch(f"{base}/en/season/{year}")
    slugs = [
        s for s in dict.fromkeys(re.findall(rf"/en/race/([a-z0-9-]+-{year})\b", index))
        if "test" not in s and "prologue" not in s
    ]
    if not slugs:
        raise NotPublished(f"{base}: no {year} rounds listed")
    return {
        s: parse_aco(series, fetch(f"{base}/en/race/{s}"), s, year)
        if _wanted(s, only) else None
        for s in slugs
    }


def _aco_key(label: str) -> str | None:
    label = label.lower()
    match = re.match(r"(?:free )?practice (\d)", label)
    if match:
        return f"practice{match[1]}"
    if label.startswith(("qualifying", "hyperpole")):
        return "qualifying" if label.startswith("qualifying") else "hyperpole"
    if label.startswith("warm"):
        return "warmup"
    return "race" if label == "race" else None


def parse_aco(series: str, raw: str, slug: str, year: int) -> dict:
    """Read a WEC/ELMS race page.

    Uses each session's timestamp and requires it to equal the printed local time in
    the circuit's zone. The page's search-engine data is ignored on purpose: it puts
    a Paris offset on local times, which is hours wrong outside central Europe.
    """
    place = venue(slug)
    if place is None:
        raise SourceError(f"{series}/{slug}: unknown circuit, add it to VENUES")
    track, town, country, zone = place
    days: list[date] = []
    sessions: dict[str, dict] = {}
    race_seen = False
    for name, day, label, local, stamp in ACO_ROW.findall(raw):
        if name:
            days.append(date(year, month(name), int(day)))
            continue
        key = _aco_key(html.unescape(label).strip())
        race_seen |= key == "race"
        if not stamp or key is None or not days:
            continue
        moment = datetime.fromtimestamp(int(stamp), UTC)
        at_track = moment.astimezone(ZoneInfo(zone))
        if at_track.strftime("%I:%M %p") != local.strip() or at_track.date() != days[-1]:
            raise SourceError(f"{series}/{slug}: {label} timestamp is not {local} at the track")
        # Several class sessions share one key: the first one starts it.
        if key not in sessions or iso(moment) < sessions[key]["start"]:
            sessions[key] = {"start": iso(moment), "end": None}
    if not days or not race_seen:
        raise SourceError(f"{series}/{slug}: timetable not recognised")

    title = re.search(rf'"name":\s*"(?:WEC|ELMS) ([^"]+?) {year}"', raw)
    name = html.unescape(title[1]) if title else slug.rsplit("-", 1)[0].replace("-", " ").title()
    hours = re.search(r"(\d+) hours", name, re.I)
    length = int(hours[1]) if hours else 6 if "lone star" in name.lower() else None
    last = max(days)
    if "race" in sessions and length:
        end = datetime.fromisoformat(sessions["race"]["start"].replace("Z", "+00:00")) + timedelta(hours=length)
        sessions["race"]["end"] = iso(end)
        last = max(last, end.astimezone(ZoneInfo(zone)).date())
    return {
        "round": None, "name": name, "track": track, "location": f"{town}, {country}",
        "flag": flag(country), "start_date": min(days).isoformat(),
        "end_date": last.isoformat(), "sessions": sessions, "tz": zone,
    }


# --- IndyCar ---------------------------------------------------------------------

INDY = "https://www.indycar.com"
INDY_TOKEN = re.compile(
    r"(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day, ([A-Z][a-z]{2}) (\d{1,2})\b"
    r"|(\d{1,2}:\d\d) ?([AP]M) ([A-Z]{2,3}) (?:NTT INDYCAR SERIES - )?"
    r"(.{3,60}?)(?= Highlights| Results| \d{1,2}:\d\d ?[AP]M| (?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,| Find Local|$)"
)


def read_indycar(series: str, year: int, only: set[str] | None = None) -> Events:
    """IndyCar."""
    index = fetch(f"{INDY}/schedule")
    slugs = list(dict.fromkeys(re.findall(rf"/Schedule/{year}/([A-Za-z0-9-]+)", index)))
    if not slugs:
        raise NotPublished(f"indycar.com: no {year} races listed")
    return {
        s: parse_indycar(fetch(f"{INDY}/Schedule/{year}/{s}"), s, year)
        if _wanted(s, only) else None
        for s in slugs
    }


def parse_indycar(raw: str, slug: str, year: int) -> dict:
    """Read an IndyCar event page. Times there are always US Eastern."""
    place = venue(slug)
    if place is None:
        raise SourceError(f"indycar/{slug}: unknown circuit, add it to VENUES")
    track, town, country, zone = place
    text = page_text(raw)
    begin = text.find("Weekend Schedule")
    stop = text.find("Find Local Radio", begin)
    if begin < 0 or stop < 0:
        raise SourceError(f"indycar/{slug}: no weekend schedule")
    is_500 = slug == "Indianapolis-500"
    # Both days of a double-header share one timetable; each page keeps its own race.
    heat = re.search(r"-Race(\d)$", slug)
    day: date | None = None
    rows: list[tuple[str, datetime]] = []
    for mon, number, clock, half, zone_name, label in INDY_TOKEN.findall(text[begin:stop] + " "):
        if mon:
            day = date(year, month(mon), int(number))
            continue
        if zone_name not in ("ET", "EST", "EDT") or day is None:
            raise SourceError(f"indycar/{slug}: expected Eastern time, got {zone_name!r}")
        moment = datetime.strptime(f"{day} {clock} {half}", "%Y-%m-%d %I:%M %p")
        rows.append((label.strip(), moment.replace(tzinfo=ZoneInfo("America/New_York"))))

    sessions: dict[str, dict] = {}
    quali_days: list[date] = []
    for label, moment in rows:
        low = label.lower()
        practice = re.match(r"practice (\d)", low)
        if low == "race" or (heat and low == f"race {heat[1]}"):
            key = "race"
        elif practice:
            key = f"practice{practice[1]}" if int(practice[1]) <= 5 else None
        elif "practice" in low:
            key = "practice"
        elif low.startswith("qualif"):
            key = "qualifying"
            if is_500:
                if moment.date() not in quali_days:
                    quali_days.append(moment.date())
                key = f"qualifying_day{len(quali_days)}" if len(quali_days) <= 2 else None
        elif low.replace("-", "").replace(" ", "").startswith("warmup"):
            key = "warmup"
        elif "carb day" in low:
            key = "carb_day"
        else:
            key = None
        if key is None:
            continue
        # One session can be listed per TV window. The first is when it starts, except
        # a race, where the earlier window is the pre-race show.
        if key not in sessions or key == "race":
            sessions[key] = {"start": iso(moment), "end": None}
    if "race" not in sessions:
        raise SourceError(f"indycar/{slug}: no race time")
    days = [m.astimezone(ZoneInfo(zone)).date() for _, m in rows]
    if heat:
        # Race 1 keeps the run-up, race 2 its own day, so the two do not overlap.
        race_day = datetime.fromisoformat(
            sessions["race"]["start"].replace("Z", "+00:00")
        ).astimezone(ZoneInfo(zone)).date()
        first = heat[1] == "1"
        keep = (lambda d: d <= race_day) if first else (lambda d: d == race_day)
        days = [d for d in days if keep(d)]
        sessions = {
            k: v for k, v in sessions.items()
            if keep(datetime.fromisoformat(v["start"].replace("Z", "+00:00"))
                    .astimezone(ZoneInfo(zone)).date())
        }
    title = re.search(r'<meta property="og:title" content="([^"]+)"', raw)
    name = html.unescape(title[1]).split("|")[0].strip() if title else ""
    if not name or name == track or "schedule" in name.lower():
        name = "IndyCar " + re.sub(r"-Race\d$", "", slug).replace("-", " ")
    if heat and f"race {heat[1]}" not in name.lower():
        name += f" Race {heat[1]}"
    return {
        "round": None, "name": name, "track": track, "location": f"{town}, {country}",
        "flag": flag(country), "start_date": min(days).isoformat(),
        "end_date": max(days).isoformat(), "sessions": sessions, "tz": zone,
    }


# --- GT World Challenge Europe (dates) ------------------------------------------

def read_gtwce(series: str, year: int, only: set[str] | None = None) -> Events:
    """GT World Challenge Europe. The calendar page carries dates only."""
    return parse_gtwce(fetch("https://www.gt-world-challenge-europe.com/calendar"), year)


def parse_gtwce(raw: str, year: int) -> Events:
    """Read the GTWCE season calendar."""
    events: Events = {}
    for item in raw.split('<li class="calendar__list-item">')[1:]:
        text = page_text(item.split("calendar__footer")[0] + ">")
        link = re.search(r'href="/event/(\d+)/([^"]+)"', item)
        dates = re.findall(r"(\d{1,2}) ([A-Z]{3}) (\d{4})", text)
        rnd = re.search(r"Round (\d+)", text)
        head = re.search(r'calendar__race-header">\s*([^<]+)', item)
        if not (link and len(dates) >= 2 and rnd and head) or int(dates[0][2]) != year:
            continue
        name = html.unescape(head[1]).strip()
        place = venue(link[2])
        if place is None:
            raise SourceError(f"gtwce/{link[2]}: unknown circuit, add it to VENUES")
        track, town, country, zone = place
        first, last = (date(int(y), month(m), int(d)) for d, m, y in dates[:2])
        events[link[1]] = {
            "round": int(rnd[1]),
            "name": name if "hours" in name.lower() else f"GTWCE {name}",
            "track": track, "location": f"{town}, {country}", "flag": flag(country),
            "start_date": first.isoformat(), "end_date": last.isoformat(),
            "sessions": {}, "tz": zone,
        }
    if not events:
        raise NotPublished(f"gtwce: no {year} rounds listed")
    return events


# --- NLS (dates) -----------------------------------------------------------------

def read_nls(series: str, year: int, only: set[str] | None = None) -> Events:
    """NLS. The site menu links the season's calendar announcement."""
    home = fetch("https://www.nuerburgring-langstrecken-serie.de/language/en/")
    link = re.search(rf'<a href="([^"]+)"[^>]*>\s*NLS {year}\b', home)
    if not link:
        raise NotPublished(f"nls: no {year} calendar linked")
    return parse_nls(fetch(link[1]), year)


def parse_nls(raw: str, year: int) -> Events:
    """Read lines such as `NLS 5 & 6: 11/12 September 2027 (double-header)`."""
    events: Events = {}
    for first, second, days, name, extra in re.findall(
        rf"NLS (\d+)(?: ?& ?(\d+))?: ([\d/]+) ([A-Z][a-z]+) {year}(?: \(([^)]*)\))?",
        page_text(raw),
    ):
        rounds = [r for r in (first, second) if r]
        numbers = days.split("/")
        if len(rounds) != len(numbers):
            raise SourceError(f"nls: cannot match rounds {rounds} to days {numbers}")
        for rnd, number in zip(rounds, numbers):
            when = date(year, month(name), int(number)).isoformat()
            suffix = " (6h)" if "6-hour" in (extra or "") else ""
            events[f"{year}-nls{rnd}"] = {
                "round": int(rnd), "name": f"NLS {rnd}{suffix}",
                "track": "Nürburgring Nordschleife", "location": "Nürburg, Germany",
                "flag": "🇩🇪", "start_date": when, "end_date": when,
                "sessions": {}, "tz": "Europe/Berlin",
            }
    if not events:
        raise NotPublished(f"nls: no {year} dates found")
    return events


# --- NASCAR Cup ------------------------------------------------------------------

def read_nascar(series: str, year: int, only: set[str] | None = None) -> Events:
    """NASCAR Cup, from the schedule feed nascar.com itself loads."""
    raw = fetch(f"https://cf.nascar.com/cacher/{year}/race_list_basic.json")
    try:
        races = json.loads(raw)["series_1"]
    except (ValueError, KeyError) as err:
        raise SourceError(f"nascar: feed not recognised ({err})") from err
    return parse_nascar(races, year)


def parse_nascar(races: list[dict], year: int) -> Events:
    """Convert the feed. Its timetable is UTC; a midnight race date means TBC."""
    eastern = ZoneInfo("America/New_York")
    events: Events = {}
    number = 0
    duels: list[tuple[date, dict | None]] = []  # belong to the Daytona 500 that follows
    for race in sorted(races, key=lambda r: (r["date_scheduled"], r["race_id"])):
        points = race.get("race_type_id") == 1
        number += points
        planned = datetime.fromisoformat(race["date_scheduled"])
        sessions: dict[str, dict] = {}
        practices = [s for s in race.get("schedule") or [] if s.get("run_type") == 1]
        for item in sorted(race.get("schedule") or [], key=lambda s: s["start_time_utc"]):
            start = datetime.fromisoformat(item["start_time_utc"]).replace(tzinfo=UTC)
            kind = item.get("run_type")
            if kind == 1:
                index = practices.index(item) + 1
                key = "practice" if len(practices) == 1 else f"practice{index}"
                if index > 5:
                    continue
            elif kind in (2, 3):
                key = "qualifying" if kind == 2 else "race"
            else:
                continue
            sessions.setdefault(key, {"start": iso(start), "end": None})
        if "race" not in sessions and (planned.hour, planned.minute) != (0, 0):
            sessions["race"] = {"start": iso(planned.replace(tzinfo=eastern)), "end": None}
        if sessions.get("qualifying") == sessions.get("race"):
            sessions.pop("qualifying", None)  # a Duel is listed as both
        for practice in [k for k in sessions if k.startswith("practice")]:
            if sessions[practice] == sessions.get("qualifying"):
                del sessions[practice]  # one combined session, listed twice
        duel = re.match(r"(?:.* )?Duel\b", race["race_name"])
        if duel:
            duels.append((planned.date(), sessions.get("race")))
            continue
        for index, (_, start) in enumerate(duels[:2], 1):
            if start:
                sessions[f"duel{index}"] = start
        days = [
            datetime.fromisoformat(s["start"].replace("Z", "+00:00")).astimezone(eastern).date()
            for s in sessions.values()
        ] + [planned.date()] + [d for d, _ in duels]
        duels = []
        sessions = dict(sorted(sessions.items(), key=lambda kv: kv[1]["start"]))
        track = race["track_name"].strip()
        events[f"{year}-{race['race_id']}"] = {
            "round": number if points else 0,  # 0: exhibition, no championship round
            "name": race["race_name"].strip(), "track": track, "location": track,
            "flag": "🇲🇽" if "Hermanos" in track else "🇺🇸",
            "start_date": min(days).isoformat(), "end_date": max(days).isoformat(),
            "sessions": sessions, "tz": "America/New_York",
        }
    if not events:
        raise NotPublished(f"nascar: no {year} races listed")
    return events


# --- FIA calendar: a check on dates and cancellations ---------------------------

FIA = {
    "f3": "fia-formula-3-championship/season-{year}/races-calendar",
    "wec": "world-endurance-championship/season-{year}/races-calendar",
    "wrc": "world-rally-championship/season-{year}/events-calendar",
}


def read_fia(series: str, year: int) -> list[dict]:
    """Events on the FIA's own page for a championship."""
    url = "https://www.fia.com/events/" + FIA[series].format(year=year)
    try:
        return parse_fia(fetch(url), year)
    except SourceError as err:
        if "HTTP 404" in str(err):
            raise NotPublished(str(err)) from err
        raise


def parse_fia(raw: str, year: int) -> list[dict]:
    """Read an FIA events-calendar page."""
    found = []
    for item in re.split(r'<div class="event-item', raw)[1:]:
        dates = re.findall(
            r'<div class="day">\s*(\d+)\s*</div>\s*<div class="month">\s*(\w+)', item)
        name = re.search(r'event-name cell">([^<]+)', item)
        link = re.search(rf'/season-{year}/([a-z0-9-]+)"', item)
        country = re.search(r"countrycode-([a-z]{2})", item)
        if not (dates and name):
            continue
        slug = link[1] if link else re.sub(r"[^a-z0-9]+", "-", name[1].lower()).strip("-")
        first = date(year, month(dates[0][1]), int(dates[0][0]))
        last = date(year, month(dates[-1][1]), int(dates[-1][0]))
        found.append({
            "slug": slug, "name": html.unescape(name[1]).strip(),
            "start_date": first.isoformat(), "end_date": last.isoformat(),
            "cancelled": "cancelled" in item[:60],
            "country": country[1].upper() if country else "",
        })
    if not found:
        raise SourceError("fia.com: calendar not recognised")
    return found


# --- Wikipedia: IMSA and WRC, and F2 and F3 until their own sites publish --------

WIKI = {
    "f2": ("{year}_Formula_2_Championship", "Feature race"),
    "f3": ("{year}_FIA_Formula_3_Championship", "Feature race"),
    "imsa": ("{year}_IMSA_SportsCar_Championship", "Length"),
    "wrc": ("{year}_World_Rally_Championship", "Finish date"),
}
# Session times IMSA publishes only as PDF. Local time; used only on a matching race day.
MANUAL = Path(__file__).with_name("imsa_sessions.json")
FLAG_CODES = {
    "MON": "MC", "SWE": "SE", "KEN": "KE", "CRO": "HR", "ESP": "ES", "POR": "PT",
    "JPN": "JP", "GRC": "GR", "GRE": "GR", "ITA": "IT", "EST": "EE", "FIN": "FI",
    "USA": "US", "GBR": "GB", "PAR": "PY", "PRY": "PY", "CHI": "CL", "CHL": "CL",
    "KSA": "SA", "SAU": "SA", "BHR": "BH", "AUS": "AU", "CAN": "CA", "MCO": "MC",
    "AUT": "AT", "AZE": "AZ", "TUR": "TR", "MEX": "MX", "QAT": "QA", "UAE": "AE",
    "ARE": "AE", "BEL": "BE", "HUN": "HU", "NED": "NL", "GER": "DE", "FRA": "FR",
    "POL": "PL", "LAT": "LV", "NZL": "NZ", "SCO": "GB",
}


def _wiki_plain(cell: str) -> str:
    """Text of a table cell without markup, references and attributes."""
    cell = re.sub(r"(?s)<ref[^>]*/>|<ref.*?</ref>|<!--.*?-->", "", cell)
    cell = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", cell)
    cell = re.sub(r"\{\{[^{}]*\}\}", "", cell)
    cell = re.sub(r"^\s*(?:nowrap|align|style|rowspan|colspan|class|scope)[^|\[]*\|", "", cell)
    return re.sub(r"\s+", " ", html.unescape(cell)).strip()


def wiki_rows(raw: str, marker: str) -> list[tuple[dict[str, str], str]]:
    """Rows of the first table whose header contains `marker`, with the raw row."""
    for table in re.findall(r"(?s)\{\|.*?\n\|\}", raw):
        parts = re.split(r"\n\|-[^\n]*", table)
        found = [(p, [_wiki_plain(h) for h in re.findall(r"\n!([^\n]*)", p)]) for p in parts]
        names = next((h for _, h in found if len(h) > 2), [])
        # {{Tooltip|Rnd.|Round}} is emptied above; the round is always column one.
        if not any(marker.lower() in n.lower() for n in names):
            continue
        names[0] = "Round"
        rows = []
        for part, head in found:
            if head == names or len(head) > 2:
                continue
            cells = [_wiki_plain(c) for c in re.findall(r"\n[!|](?!\})([^\n]*)", "\n" + part.lstrip("\n"))]
            if len(cells) >= len(names) - 1 and cells[0].isdigit():
                rows.append((dict(zip(names, cells)), part))
        return rows
    return []


def _wiki_day(text: str, year: int) -> date:
    """`13 March` or `January 30/31` (first day)."""
    match = re.search(r"(\d{1,2}) ([A-Z][a-z]+)", text)
    if match:
        return date(year, month(match[2]), int(match[1]))
    match = re.search(r"([A-Z][a-z]+) (\d{1,2})", text)
    if match:
        return date(year, month(match[1]), int(match[2]))
    raise SourceError(f"wikipedia: no date in {text!r}")


_wiki_lock = threading.Lock()


def read_wiki(series: str, year: int, only: set[str] | None = None) -> Events:
    """A season article's calendar table."""
    title, marker = WIKI[series]
    url = f"https://en.wikipedia.org/wiki/{title.format(year=year)}?action=raw"
    try:
        raw = _fetch_wiki(url)
    except SourceError as err:
        if "HTTP 404" in str(err):
            raise NotPublished(str(err)) from err
        raise
    return parse_wiki(series, raw, year)


def _fetch_wiki(url: str) -> str:
    """One page at a time, and a pause when Wikipedia asks to slow down."""
    with _wiki_lock:
        for pause in (15, 30, 0):
            time.sleep(1)
            try:
                return fetch(url)
            except SourceError as err:
                if "HTTP 429" not in str(err) or not pause:
                    raise
            time.sleep(pause)
    raise AssertionError("unreachable")


def parse_wiki(series: str, raw: str, year: int) -> Events:
    """Convert the calendar table of a season article."""
    events: Events = {}
    for row, source in wiki_rows(raw, WIKI[series][1]):
        flag_code = re.search(r"\{\{flag(?:icon|deco)?\|([A-Z]{3})", source)
        code = FLAG_CODES.get(flag_code[1], "") if flag_code else "US"
        emoji = "".join(chr(0x1F1E6 + ord(c) - 65) for c in code) or "🏁"
        number = int(row["Round"])
        if series == "wrc":
            place = next(v for k, v in row.items() if "headquarters" in k)
            name = next(v for k, v in row.items() if k == "Rally")
            track, location = name, place
            first, last = _wiki_day(row["Start date"], year), _wiki_day(row["Finish date"], year)
            sessions, zone = {}, None
        elif series == "imsa":
            name, track, location = row["Race"], row["Circuit"], row["Location"]
            if "Ontario" in location:
                emoji = "🇨🇦"
            first = last = _wiki_day(row["Date"], year)
            if row["Length"].startswith("24"):
                last += timedelta(days=1)
            sessions, zone = {}, "America/New_York"
        else:
            track, _, town = row["Circuit"].partition(", ")
            name, location = f"{town or track} {series.upper()}", town or track
            last = _wiki_day(row["Feature race"], year)
            first = _wiki_day(row["Sprint race"], year) - timedelta(days=1)  # practice day
            sessions, zone = {}, None
        events[f"{year}-round{number}"] = {
            "round": number, "name": name, "track": track, "location": location,
            "flag": emoji, "start_date": first.isoformat(), "end_date": last.isoformat(),
            "sessions": sessions, "tz": zone, "origin": "wikipedia",
        }
        length = re.match(r"(?:(\d+) hours?)?,? ?(?:(\d+) minutes)?", row.get("Length", ""))
        if length and length[0]:
            events[f"{year}-round{number}"]["race_minutes"] = 60 * int(length[1] or 0) + int(length[2] or 0)
    if not events:
        raise NotPublished(f"wikipedia: no {year} calendar table for {series}")
    if series == "imsa":
        add_manual_sessions(events, json.loads(MANUAL.read_text(encoding="utf-8")), year)
    return events


def add_manual_sessions(events: Events, manual: list[dict], year: int) -> None:
    """Attach hand-entered IMSA timetables. A moved race drops its old timetable."""
    for item in manual:
        zone = ZoneInfo(item["tz"])

        def instant(text: str | None) -> str | None:
            return iso(datetime.fromisoformat(text).replace(tzinfo=zone)) if text else None

        sessions = {
            k: {"start": instant(v[0]), "end": instant(v[1])} for k, v in item["sessions"].items()
        }
        days = sorted(v[0][:10] for v in item["sessions"].values())
        if not days[0].startswith(str(year)):
            continue
        if item.get("test"):
            fields = {k: item[k] for k in ("name", "track", "location", "flag", "tz")}
            events[item["test"]] = {
                "round": 0, **fields, "start_date": days[0], "end_date": days[-1],
                "sessions": sessions, "origin": "wikipedia",
            }
            continue
        race_day = item["sessions"]["race"][0][:10]
        for event in events.values():
            if event["start_date"] == race_day:
                event.update(sessions=sessions, start_date=days[0], tz=item["tz"])


def read_formula_or_wiki(series: str, year: int, only: set[str] | None = None) -> Events:
    """F2 and F3: their own site once it has the season, Wikipedia's dates before."""
    try:
        return read_formula(series, year, only)
    except NotPublished:
        return read_wiki(series, year, only)


# --- MotoGP, Moto2 and Moto3: one feed, the one behind motogp.com's calendar -------

MOTO_CLASSES = {"motogp": "MGP", "moto2": "MT2", "moto3": "MT3"}
MOTO_SESSIONS = {
    "FP": "practice", "FP1": "practice1", "FP2": "practice2", "FP3": "practice3",
    "FP4": "practice4", "PR": "practice", "SPQ": "sprint_qualifying",
    "Q1": "qualifying1", "Q2": "qualifying2", "SPR": "sprint", "WUP": "warmup", "RAC": "race",
}
# Towns the feed leaves empty or names after a district, by a word in the circuit's name.
MOTO_TOWNS = {
    "Chang": "Buriram", "Lusail": "Lusail", "Goi\u00e2nia": "Goi\u00e2nia", "G\u00e1lvez": "Buenos Aires",
    "Americas": "Austin, Texas", "Barcelona": "Montmel\u00f3", "Sachsenring": "Hohenstein-Ernstthal",
    "Brno": "Brno", "Silverstone": "Silverstone", "Misano": "Misano Adriatico",
    "Arag\u00f3n": "Alca\u00f1iz", "Mandalika": "Mandalika", "Adelaide": "Adelaide",
}
_moto_lock = threading.Lock()
_moto_pages: dict[int, str] = {}


def read_moto(series: str, year: int, only: set[str] | None = None) -> Events:
    """One Grand Prix class. The three share one download per run."""
    with _moto_lock:
        if year not in _moto_pages:
            _moto_pages[year] = fetch(
                f"https://api.motogp.pulselive.com/motogp/v1/events?seasonYear={year}"
            )
    return parse_moto(series, _moto_pages[year], year)


def parse_moto(series: str, raw: str, year: int) -> Events:
    """Events of one class. Sessions appear in the feed a few weeks before a round."""
    zones = {z.lower(): z for z in available_timezones()}
    events: Events = {}
    for item in json.loads(raw):
        if item.get("kind") != "GP":
            continue
        name = re.search(r"GRAND PRIX OF .*", item["name"].strip().upper())
        if not name:
            raise SourceError(f"{series}: unexpected event name {item['name']!r}")
        title = " ".join(
            w.lower() if w in ("OF", "THE", "AND") else w.capitalize() for w in name[0].split()
        )
        circuit = item["circuit"]
        zone = zones.get(item["time_zone"].lower())
        if not zone:
            raise SourceError(f"{series} {title}: unknown time zone {item['time_zone']!r}")
        days = [item["date_start"][:10], item["date_end"][:10]]
        sessions: dict[str, dict] = {}
        # A stopped race that is run again appears as RAC2; the first valid entry counts.
        for row in sorted(item.get("broadcasts") or [], key=lambda r: r["shortname"]):
            if row["type"] != "SESSION" or (row.get("category") or {}).get("acronym") != MOTO_CLASSES[series]:
                continue
            if "CANCEL" in (row.get("status") or ""):
                continue
            short = re.sub(r"^(RAC|SPR)\d$", r"\1", row["shortname"])
            key = MOTO_SESSIONS.get(short)
            if not key:
                raise SourceError(f"{series} {title}: unknown session {row['shortname']!r}")
            if key in sessions:
                if short != row["shortname"]:
                    continue
                raise SourceError(f"{series} {title}: {key} is listed twice")
            start, end = (datetime.fromisoformat(row[k]) for k in ("date_start", "date_end"))
            if start.utcoffset() != start.replace(tzinfo=ZoneInfo(zone)).utcoffset():
                raise SourceError(f"{series} {title}: {key} is not in the track's time zone")
            sessions[key] = {"start": iso(start), "end": iso(end) if end > start else None}
            days.append(row["date_start"][:10])
        town = next((t for w, t in MOTO_TOWNS.items() if w in circuit["name"]), circuit["city"])
        events[item["id"]] = {
            "round": item["sequence"], "name": title, "track": circuit["name"],
            "location": f"{town}, {circuit['country']}" if town else circuit["country"],
            "flag": "".join(chr(0x1F1E6 + ord(c) - 65) for c in item["country"]),
            "start_date": min(days), "end_date": max(days), "sessions": sessions, "tz": zone,
        }
        if "CANCEL" in (item.get("status") or ""):
            events[item["id"]]["cancelled"] = True
    if not events:
        raise NotPublished(f"{series}: no {year} rounds in the feed")
    return events


READERS = {
    "f1": read_formula, "f2": read_formula_or_wiki, "f3": read_formula_or_wiki,
    "wec": read_aco, "elms": read_aco, "indycar": read_indycar,
    "gtwce": read_gtwce, "nls": read_nls, "nascar": read_nascar, "wrc": read_wiki,
    "imsa": read_wiki, "motogp": read_moto, "moto2": read_moto, "moto3": read_moto,
}

# --- Second source: compared, never published -----------------------------------

LIGHTSOUTS = {
    "f1": "formula-1", "f2": "formula-2", "f3": "formula-3",
    "wec": "wec", "indycar": "indycar-series", "imsa": "imsa-sportscar-championship",
}


def read_second(series: str) -> set[tuple[int, int, int, int]] | None:
    """Race starts according to lightsouts.com as (month, day, hour, minute) UTC."""
    if series not in LIGHTSOUTS:
        return None
    text = page_text(fetch(f"https://lightsouts.com/{LIGHTSOUTS[series]}"))
    return {
        (month(m), int(d), int(h), int(mi))
        for m, d, h, mi in re.findall(r"\bRace ([A-Z][a-z]{2}) (\d{1,2}) (\d\d):(\d\d) UTC", text)
    } or None
