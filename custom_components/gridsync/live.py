"""Works out whether a session is upcoming, live or finished.

Practice and timed races end on the clock, so their end in the schedule is enough.
Everything else can be moved by red flags. For those the series' own timing is asked,
from shortly before its usual end, every ten minutes, until it says the
session is over. When it gives no answer, the planned end plus a margin is used.

An event with a `live_window`, such as a rally, is live for that whole time. Its sessions
then follow each other without a break.
"""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

ASK_EVERY = timedelta(minutes=10)
MARGIN = timedelta(minutes=20)
FRESH = timedelta(minutes=22)  # an answer older than this no longer keeps a session live
LONGEST_EXTRA = timedelta(hours=3)
TIMEOUT = aiohttp.ClientTimeout(total=15)
RUNNING, FINISHED = "running", "finished"
ERRORS = (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError, TypeError, AttributeError, IndexError)

# Minutes after the start: when to ask first, and how long the session usually takes.
# Only sessions that do not end on the clock are listed.
OPEN_ENDED: dict[str, dict[str, tuple[int, int]]] = {
    "f1": {"sprint_qualifying": (42, 44), "qualifying": (57, 60), "sprint": (28, 35), "race": (85, 110)},
    "f2": {"qualifying": (30, 30), "sprint_race": (40, 50), "feature_race": (55, 65)},
    "f3": {"qualifying": (30, 30), "sprint_race": (35, 45), "feature_race": (40, 50)},
    "motogp": {"sprint_qualifying": (15, 15), "qualifying1": (15, 15), "qualifying2": (15, 15),
               "sprint": (18, 25), "race": (35, 45)},
    "moto2": {"qualifying1": (15, 15), "qualifying2": (15, 15), "race": (30, 40)},
    "moto3": {"qualifying1": (15, 15), "qualifying2": (15, 15), "race": (28, 40)},
    "indycar": {**{f"practice{n}": (60, 75) for n in range(1, 6)}, "practice": (30, 60),
                "qualifying": (65, 90), "race": (100, 150)},
    "nascar": {"qualifying": (45, 90), "duel1": (45, 60), "duel2": (45, 60), "race": (150, 210)},
    "wec": {"qualifying": (60, 90)},
    "imsa": {"qualifying": (60, 75)},
}
DEFAULT_MINUTES = {"race": 180}  # a session with no end and no rule: 90 otherwise


def parse_time(value: Any) -> datetime | None:
    """An aware UTC datetime, or None."""
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


@dataclass
class Watch:
    """What is known about one session that has no fixed end."""

    asked: datetime | None = None
    running: datetime | None = None  # last time the source said so
    ended: datetime | None = None
    settled: bool = False  # no need to ask again


class LiveTracker:
    """Keeps the state of the sessions of every followed series."""

    def __init__(self, http: aiohttp.ClientSession) -> None:
        self._http = http
        self._watched: dict[tuple[str, str, str], Watch] = {}

    def describe(
        self, series: str, sessions: dict, now: datetime, window: dict | None = None
    ) -> dict[str, dict]:
        """The sessions with their `state`, and `ended` where the source told us."""
        result = {}
        for key, session in (sessions or {}).items():
            row = dict(session) if isinstance(session, dict) else {"start": session, "end": None}
            row["state"] = self.state(series, sessions, key, now, window)
            watch = self._watched.get((series, key, str(row.get("start"))))
            if watch and watch.ended and row["state"] == "finished":
                row["ended"] = watch.ended.isoformat()
            result[key] = row
        return result

    def state(
        self, series: str, sessions: dict, key: str, now: datetime, window: dict | None = None
    ) -> str:
        """`upcoming`, `live` or `finished`."""
        start, end = _times(sessions[key])
        if start is None or now < start:
            return "upcoming"
        later = [s for s, _ in map(_times, sessions.values()) if s and s > start]
        until = _times(window)[1] if window else None
        if until:
            return "finished" if now >= until or (later and now >= min(later)) else "live"
        rule = OPEN_ENDED.get(series, {}).get(key)
        if rule is None:
            end = end or start + timedelta(minutes=DEFAULT_MINUTES.get(key, 90))
            return "finished" if now >= end else "live"
        if later and now >= min(later):
            return "finished"
        watch = self._watched.get((series, key, _start_text(sessions[key])))
        if watch and watch.ended:
            return "finished"
        planned = end or start + timedelta(minutes=rule[1])
        if watch and watch.running and now - watch.running <= FRESH and now < planned + LONGEST_EXTRA:
            return "live"
        return "finished" if now >= planned + MARGIN else "live"

    def due(self, series: str, sessions: dict, now: datetime) -> str | None:
        """The session to ask about now, if any."""
        for key in sessions or {}:
            rule = OPEN_ENDED.get(series, {}).get(key)
            start, _ = _times(sessions[key])
            if rule is None or start is None or series not in SOURCES:
                continue
            if now < start + timedelta(minutes=rule[0]):
                continue
            watch = self._watched.get((series, key, _start_text(sessions[key])), Watch())
            if watch.settled or (watch.asked and now - watch.asked < ASK_EVERY):
                continue
            if self.state(series, sessions, key, now) == "live" or watch.ended:
                return key
        return None

    async def ask(self, series: str, sessions: dict, key: str, now: datetime) -> None:
        """Ask the sources in order of trust until one knows this session."""
        start, _ = _times(sessions[key])
        watch = self._watched.setdefault((series, key, _start_text(sessions[key])), Watch())
        watch.asked = now
        answer = None
        for read in SOURCES[series]:
            try:
                answer = await read(self._http, series, key, start, watch.running is not None)
            except ERRORS as err:
                _LOGGER.debug("%s %s: %s gave no answer (%s)", series, key, read.__name__, err)
            if answer:
                break
        if answer == RUNNING:
            watch.running, watch.ended = now, None
        elif answer == FINISHED:
            # Qualifying can say "finished" between two parts: look once more.
            watch.settled = watch.ended is not None or "qualifying" not in key
            watch.ended = watch.ended or now
        elif watch.ended:
            watch.settled = True

    def forget(self, now: datetime) -> None:
        """Drop sessions that are long over."""
        for name in [n for n in self._watched if (t := parse_time(n[2])) is None or now - t > timedelta(days=2)]:
            del self._watched[name]


def in_window(window: Any, now: datetime) -> bool:
    """Whether an event that is live as a whole is on."""
    start, end = _times(window) if isinstance(window, dict) else (None, None)
    return bool(start and end and start <= now < end)


def _start_text(session: Any) -> str:
    return str(session.get("start") if isinstance(session, dict) else session)


def _times(session: Any) -> tuple[datetime | None, datetime | None]:
    if isinstance(session, dict):
        return parse_time(session.get("start")), parse_time(session.get("end"))
    return parse_time(session), None


# --- Sources ------------------------------------------------------------------------
# Each answers RUNNING, FINISHED, or None when it is not showing this session.

async def _json(http: aiohttp.ClientSession, url: str, **params: str) -> tuple[Any, datetime | None]:
    async with http.get(url, params=params, timeout=TIMEOUT) as response:
        response.raise_for_status()
        changed = response.headers.get("Last-Modified")
        body = json.loads((await response.read()).decode("utf-8-sig"))
    return body, parsedate_to_datetime(changed) if changed else None


async def read_f1(http, series, key, start, seen) -> str | None:
    """Formula 1's live timing."""
    info, _ = await _json(http, "https://livetiming.formula1.com/static/SessionInfo.json")
    return parse_f1(info, start)


def parse_f1(info: dict, start: datetime) -> str | None:
    sign = "" if info["GmtOffset"].startswith("-") else "+"
    begun = datetime.fromisoformat(f"{info['StartDate']}{sign}{info['GmtOffset'][:6 - len(sign)]}")
    if abs(begun - start) > timedelta(minutes=45):
        return None
    return {
        "Started": RUNNING, "Aborted": RUNNING,
        "Finished": FINISHED, "Finalised": FINISHED, "Ends": FINISHED,
    }.get(info.get("SessionStatus"))


F2_HUB = "https://ltss.fiaformula2.com/streaming"


async def read_f2(http, series, key, start, seen) -> str | None:
    """Formula 2 and 3 share one live timing server (SignalR)."""
    hub = json.dumps([{"name": "streaming"}])
    base = {"clientProtocol": "1.5", "connectionData": hub}
    hello, _ = await _json(http, f"{F2_HUB}/negotiate", **base)
    query = {**base, "transport": "serverSentEvents", "connectionToken": hello["ConnectionToken"]}
    async with http.get(f"{F2_HUB}/connect", params=query, timeout=TIMEOUT) as stream:
        stream.raise_for_status()
        await stream.content.readline()
        await _json(http, f"{F2_HUB}/start", **query)
        call = {"H": "streaming", "M": "GetData2", "A": [series.upper(), ["sessionfeed", "racedetailsfeed"]], "I": 0}
        async with http.post(
            f"{F2_HUB}/send", params=query, data={"data": json.dumps(call)}, timeout=TIMEOUT
        ) as response:
            response.raise_for_status()
            answer = json.loads(await response.text())
    return parse_f2(answer["R"], key, start)


def parse_f2(feeds: dict, key: str, start: datetime) -> str | None:
    said, value = feeds["sessionfeed"]
    name = feeds["racedetailsfeed"][1]["Session"].lower()
    if parse_time(said) < start - timedelta(minutes=5) or key.split("_")[0] not in name:
        return None
    return {
        "Started": RUNNING, "Aborted": RUNNING, "Finished": FINISHED, "Finalised": FINISHED,
    }.get(value["Value"])


async def read_indycar(http, series, key, start, seen) -> str | None:
    """The file behind IndyCar's leaderboard."""
    body, changed = await _json(
        http, "https://indycar.blob.core.windows.net/racecontrol/timingscoring-ris.json")
    return parse_indycar(body["timing_results"]["heartbeat"], changed, key, start)


def parse_indycar(beat: dict, changed: datetime | None, key: str, start: datetime) -> str | None:
    kind = {"p": "P", "q": "Q", "r": "R"}[key[0]]
    if beat["Series"] != "I" or beat["SessionType"] != kind or changed is None or changed < start:
        return None  # "L" is the junior series
    if beat["SessionStatus"] not in ("CHECKERED", "COLD"):
        return RUNNING
    part = beat.get("preamble", "").strip()
    between = part in ("Q1.I", "Q2.I", "Q3.I") or (kind == "P" and part[-3:] in ("A.I", "B.I"))
    return None if between else FINISHED


async def read_nascar(http, series, key, start, seen) -> str | None:
    """NASCAR's live feed."""
    feed, _ = await _json(http, "https://cf.nascar.com/live/feeds/live-feed.json")
    return parse_nascar(feed, key, seen)


def parse_nascar(feed: dict, key: str, seen: bool) -> str | None:
    kind = {"qualifying": 2, "race": 3}.get(key)
    if kind is None or feed["series_id"] != 1 or feed["run_type"] != kind:
        return FINISHED if seen else None  # it has moved on
    if feed["flag_state"] == 4:
        return FINISHED
    if feed["flag_state"] == 9:  # not active: before the start, or after the end
        return FINISHED if seen else None
    return RUNNING


MOTO_NAMES = {"race": "RAC", "sprint": "SPR", "qualifying1": "Q1", "qualifying2": "Q2"}


async def read_moto(http, series, key, start, seen) -> str | None:
    """MotoGP's live timing, for its three classes."""
    body, _ = await _json(
        http, "https://api.motogp.pulselive.com/motogp/v1/timing-gateway/livetiming-lite")
    return parse_moto(body["head"], series, key, start, seen)


def parse_moto(head: dict, series: str, key: str, start: datetime, seen: bool) -> str | None:
    day = datetime.strptime(str(head["datet"]), "%Y%m%d").replace(tzinfo=timezone.utc)
    ours = (
        head["category"].lower() == series and head["session_shortname"] == MOTO_NAMES.get(key)
        and abs(day + timedelta(hours=12) - start) <= timedelta(hours=26)
    )
    if not ours:
        return FINISHED if seen else None
    if head["session_status_id"] == "F":
        return FINISHED
    return None if head["session_status_id"] == "N" else RUNNING


ESPN = {"f1": "f1", "indycar": "irl", "nascar": "nascar-premier"}


async def read_espn(http, series, key, start, seen) -> str | None:
    """ESPN, when the series itself gives no answer. Races only, except for F1."""
    if series != "f1" and key != "race":
        return None
    days = "-".join((start + timedelta(days=d)).strftime("%Y%m%d") for d in (-1, 1))
    body, _ = await _json(
        http, f"https://site.api.espn.com/apis/site/v2/sports/racing/{ESPN[series]}/scoreboard", dates=days)
    return parse_espn(body, start)


def parse_espn(body: dict, start: datetime) -> str | None:
    for event in body.get("events", []):
        for part in event["competitions"]:
            if abs(parse_time(part["date"]) - start) <= timedelta(minutes=45):
                kind = part["status"]["type"]
                if kind["completed"]:
                    return FINISHED
                return RUNNING if kind["state"] == "in" else None
    return None


SOURCES = {
    "f1": (read_f1, read_espn), "f2": (read_f2,), "f3": (read_f2,),
    "motogp": (read_moto,), "moto2": (read_moto,), "moto3": (read_moto,),
    "indycar": (read_indycar, read_espn), "nascar": (read_nascar, read_espn),
}
