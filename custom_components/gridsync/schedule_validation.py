"""Structural validation for the GridSync schedule JSON.

Shared by the standalone `tools/validate_schedule.py` CLI and, from Phase 2, the
remote-schedule fetcher — so the pipeline and the integration enforce exactly one
definition of "valid".

Errors mean the payload is wrong or would break the integration; warnings mean it
is usable but violates a documented convention. Callers gate on errors only.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any

try:  # imported as part of the integration package
    from .const import SERIES
except ImportError:  # standalone CLI, with the package directory on sys.path
    from const import SERIES

# start_date / end_date: bare calendar dates, no time, no zone.
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Session instants: UTC, always, and always to whole minutes.
UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00Z$")

MAX_EVENTS_PER_SERIES = 3

VALID_SESSION_KEYS = frozenset({
    "practice1", "practice2", "practice3", "practice4", "practice5", "practice",
    "free_practice",
    "qualifying", "qualifying1", "qualifying2", "qualifying_day1", "qualifying_day2",
    "qualifying_race", "qualifying_race1", "qualifying_race2",
    "top_qualifying", "sprint_qualifying", "sprint", "sprint_race", "feature_race",
    "hyperpole", "hyperpole1", "hyperpole2", "test_day", "warmup",
    "carb_day", "duel1", "duel2", "shakedown", "day1", "day2", "day3", "power_stage",
    "race", "race1", "race2", "race3",
})


def validate_schedule(
    schedule: Any,
    today: date | None = None,
    require_future_events: bool = True,
) -> tuple[list[str], list[str]]:
    """Validate a parsed schedule. Returns (errors, warnings).

    `require_future_events` is the difference between the two callers. The update
    pipeline must produce only upcoming events, so a past `end_date` is an error.
    The integration reads the same file for weeks afterwards, by which time events
    have legitimately passed — there it is a warning, so a merely stale file is
    still usable rather than rejected outright.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if today is None:
        today = datetime.now(timezone.utc).date()

    if not isinstance(schedule, dict):
        return ([f"Top level must be an object, got {type(schedule).__name__}"], [])

    if not schedule.get("version"):
        errors.append("Missing version")
    if not schedule.get("last_updated"):
        errors.append("Missing last_updated")

    series_map = schedule.get("series")
    if not isinstance(series_map, dict):
        errors.append("Missing or malformed series object")
        return (errors, warnings)

    for key in SERIES:
        if key not in series_map:
            errors.append(f"Missing series: {key}")

    for series_key, series in series_map.items():
        if not isinstance(series, dict):
            errors.append(f"{series_key}: series must be an object")
            continue
        _validate_series(
            series_key, series, today, require_future_events, errors, warnings
        )

    return (errors, warnings)


def _validate_series(
    series_key: str,
    series: dict,
    today: date,
    require_future_events: bool,
    errors: list[str],
    warnings: list[str],
) -> None:
    """Validate one series and its events."""
    # Accessed by direct index in coordinator.py — a missing key takes every series offline.
    for field in ("name", "short_name"):
        if not series.get(field):
            errors.append(f"{series_key}: missing {field}")
    for field in ("logo", "color"):
        if not series.get(field):
            warnings.append(f"{series_key}: missing {field}")

    events = series.get("events")
    if not isinstance(events, list):
        errors.append(f"{series_key}: missing or malformed events list")
        return

    if len(events) > MAX_EVENTS_PER_SERIES:
        errors.append(
            f"{series_key}: {len(events)} events (max {MAX_EVENTS_PER_SERIES})"
        )
    elif len(events) < MAX_EVENTS_PER_SERIES:
        warnings.append(
            f"{series_key}: {len(events)} events — expected {MAX_EVENTS_PER_SERIES}; "
            "state the reason in the run summary"
        )

    rounds: dict[Any, int] = {}
    start_dates: list[str] = []

    for index, event in enumerate(events):
        if not isinstance(event, dict):
            errors.append(f"{series_key}[{index}]: event must be an object")
            continue

        label = f"{series_key}[{index}] {event.get('name') or '<unnamed>'!r}"
        _validate_event(
            label, event, today, require_future_events, errors, warnings
        )

        round_no = event.get("round")
        if round_no is not None:
            if round_no in rounds:
                errors.append(f"{label}: duplicate round number {round_no}")
            rounds[round_no] = index

        start = event.get("start_date")
        if isinstance(start, str):
            start_dates.append(start)

    if start_dates != sorted(start_dates):
        warnings.append(f"{series_key}: events are not in chronological order")

    numeric_rounds = sorted(r for r in rounds if isinstance(r, int))
    if numeric_rounds:
        missing = [
            r
            for r in range(numeric_rounds[0], numeric_rounds[-1] + 1)
            if r not in rounds
        ]
        if missing:
            # Legal — cancelled rounds and partial support calendars both cause gaps.
            warnings.append(
                f"{series_key}: gap in round numbering, missing {missing} — confirm intended"
            )


def _validate_event(
    label: str,
    event: dict,
    today: date,
    require_future_events: bool,
    errors: list[str],
    warnings: list[str],
) -> None:
    """Validate one event and its sessions."""
    # Accessed by direct index in coordinator.py.
    for field in ("name", "track", "location", "round"):
        if event.get(field) in (None, ""):
            errors.append(f"{label}: missing {field}")
    if not event.get("flag"):
        warnings.append(f"{label}: missing flag")

    start_date = _validate_date(label, event, "start_date", errors)
    end_date = _validate_date(label, event, "end_date", errors)

    if start_date and end_date and start_date > end_date:
        errors.append(f"{label}: start_date {start_date} is after end_date {end_date}")
    if end_date and end_date < today:
        stale = f"{label}: end_date {end_date} is in the past (today {today} UTC)"
        (errors if require_future_events else warnings).append(stale)

    sessions = event.get("sessions", {})
    if not isinstance(sessions, dict):
        errors.append(f"{label}: sessions must be an object")
        return
    if not sessions:
        # Documented and verified safe: keeps days_until working for an event whose
        # timetable has not been published yet.
        warnings.append(f"{label}: no sessions — timetable not published?")
        return

    parsed: list[tuple[str, datetime, datetime | None]] = []

    for key, value in sessions.items():
        session_label = f"{label}.{key}"

        if key not in VALID_SESSION_KEYS:
            errors.append(f"{session_label}: invalid session key")

        if not isinstance(value, dict):
            errors.append(f"{session_label}: must be an object with start and end")
            continue

        start = _validate_instant(session_label, value, "start", errors, required=True)
        if start is None:
            continue
        end = _validate_instant(session_label, value, "end", errors, required=False)

        if end is not None and end <= start:
            errors.append(f"{session_label}: end must be after start")
            end = None

        parsed.append((key, start, end))

    if [s for _, s, _ in parsed] != sorted(s for _, s, _ in parsed):
        warnings.append(f"{label}: sessions are not in chronological order")

    parsed.sort(key=lambda item: item[1])
    for (key_a, _, end_a), (key_b, start_b, _) in zip(parsed, parsed[1:]):
        if end_a is not None and start_b < end_a:
            errors.append(f"{label}: sessions {key_a!r} and {key_b!r} overlap")


def _validate_date(
    label: str, event: dict, field: str, errors: list[str]
) -> date | None:
    """Validate a bare YYYY-MM-DD field. Returns the parsed date, or None."""
    raw = event.get(field)
    if not raw:
        errors.append(f"{label}: missing {field}")
        return None
    if not isinstance(raw, str) or not DATE_RE.match(raw):
        errors.append(f"{label}: {field} must be bare YYYY-MM-DD, got {raw!r}")
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        errors.append(f"{label}: {field} is not a real date — {raw!r}")
        return None


def _validate_instant(
    label: str, session: dict, field: str, errors: list[str], required: bool
) -> datetime | None:
    """Validate a UTC session instant. Returns the parsed datetime, or None."""
    raw = session.get(field)
    if raw is None:
        # A null end is meaningful (lap- or flag-decided race); a null start is not.
        if required:
            errors.append(f"{label}: {field} must not be null — omit the session instead")
        return None
    if not isinstance(raw, str) or not UTC_RE.match(raw):
        errors.append(
            f"{label}: {field} must be YYYY-MM-DDTHH:MM:00Z, got {raw!r}"
        )
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        errors.append(f"{label}: {field} is not a real timestamp — {raw!r}")
        return None
