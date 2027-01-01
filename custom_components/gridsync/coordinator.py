"""Data coordinator for GridSync Motorsport Tracker."""
from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timezone, timedelta, date
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    AVAILABLE_SERIES,
    CONF_SERIES,
    CONF_DAYS_FILTER,
    CONF_REMOTE_ENABLED,
    CONF_REMOTE_URL,
    DEFAULT_REMOTE_URL,
    FETCH_INTERVAL_HOURS,
    FETCH_INTERVAL_RACE_HOURS,
    FETCH_TIMEOUT_SECONDS,
    SCHEDULE_FILE,
    STORAGE_KEY,
    STORAGE_VERSION,
    UPDATE_INTERVAL_HOURS,
)
from .live import LiveTracker, in_window
from .logos import find_logos
from .schedule_validation import validate_schedule

_LOGGER = logging.getLogger(__name__)

RALLY = "rally"  # live_session while a rally is on, before its first listed session


def _schedule_timestamp(schedule: dict | None) -> datetime | None:
    """Parse a schedule's last_updated into an aware datetime, or None."""
    if not isinstance(schedule, dict):
        return None
    raw = schedule.get("last_updated")
    if not isinstance(raw, str) or not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


class GridSyncCoordinator(DataUpdateCoordinator):
    """GridSync data update coordinator."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(hours=UPDATE_INTERVAL_HOURS),
        )
        self.entry = entry
        self._schedule_data: dict = {}
        self._store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._cache: dict | None = None
        self._cache_loaded = False
        self._bundled: dict | None = None
        self.logos: dict[str, str] = {}
        self.live = LiveTracker(async_get_clientsession(hass))
        self._ticking = False

    @property
    def remote_enabled(self) -> bool:
        """Whether the schedule is refreshed from the remote URL."""
        return self.entry.options.get(
            CONF_REMOTE_ENABLED, self.entry.data.get(CONF_REMOTE_ENABLED, True)
        )

    @property
    def remote_url(self) -> str:
        """URL the schedule is fetched from."""
        return (
            self.entry.options.get(
                CONF_REMOTE_URL, self.entry.data.get(CONF_REMOTE_URL, "")
            )
            or DEFAULT_REMOTE_URL
        )

    @property
    def selected_series(self) -> list[str]:
        """Always read fresh from options, falling back to data. Retired series are skipped."""
        chosen = self.entry.options.get(
            CONF_SERIES, self.entry.data.get(CONF_SERIES, [])
        )
        return [s for s in chosen if s in AVAILABLE_SERIES]

    @property
    def days_filter(self) -> int:
        """Days filter — 0 means show all."""
        val = self.entry.options.get(
            CONF_DAYS_FILTER, self.entry.data.get(CONF_DAYS_FILTER, 0)
        )
        try:
            return int(val)
        except (TypeError, ValueError):
            return 0

    async def _async_update_data(self) -> dict[str, Any]:
        """Refresh the schedule if it's due, then process whichever copy is newest."""
        try:
            if not self._cache_loaded:
                self._cache = await self._store.async_load()
                self._cache_loaded = True

            # Re-read every cycle rather than caching, so a hand-placed file is
            # picked up on the next tick without needing an integration reload —
            # how this behaved before the remote fetch existed.
            self._bundled = await self.hass.async_add_executor_job(
                self._load_bundled
            )
            self.logos = await self.hass.async_add_executor_job(find_logos)

            if self.remote_enabled and self._fetch_is_due():
                # Never fatal: a failed refresh leaves the previous copy in place.
                await self.async_fetch_remote()

            schedule = self._active_schedule()
            if schedule is None:
                raise UpdateFailed("No usable GridSync schedule available")
            return self._process_schedule(schedule)
        except UpdateFailed:
            raise
        except Exception as err:
            raise UpdateFailed(f"Error loading GridSync schedule: {err}") from err

    def _load_bundled(self) -> dict | None:
        """Load the schedule shipped with the integration. Blocking — executor only."""
        schedule_path = os.path.join(os.path.dirname(__file__), SCHEDULE_FILE)
        try:
            with open(schedule_path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError) as err:
            _LOGGER.warning("Bundled schedule is unreadable: %s", err)
            return None

    def _active_schedule(self) -> dict | None:
        """Return whichever of the cached and bundled schedules is newer."""
        cached = (self._cache or {}).get("schedule")
        bundled = self._bundled

        if cached is None:
            return bundled
        if bundled is None:
            return cached

        cached_at = _schedule_timestamp(cached)
        bundled_at = _schedule_timestamp(bundled)

        if cached_at is None:
            return bundled if bundled_at is not None else cached
        if bundled_at is None:
            return cached
        # A package upgrade can ship a seed newer than a long-stale cache.
        return bundled if bundled_at > cached_at else cached

    def _fetch_is_due(self) -> bool:
        """True when the last successful check is older than the current interval.

        The time is stored, so restarts do not trigger extra checks. A failed check
        is not recorded and is retried on the next hourly tick.
        """
        last_fetch = (self._cache or {}).get("last_fetch")
        if not last_fetch:
            return True
        try:
            age = dt_util.now() - datetime.fromisoformat(last_fetch)
        except (ValueError, TypeError):
            return True
        hours = FETCH_INTERVAL_RACE_HOURS if self._race_is_on() else FETCH_INTERVAL_HOURS
        # Half a tick of slack, so jitter cannot stretch the interval by an hour. A
        # clock that was set back must not block checks either.
        return not timedelta(0) <= age < timedelta(hours=hours - 0.5)

    def _race_is_on(self) -> bool:
        """True from the day before a selected series' event until its last day."""
        today = dt_util.utcnow().date()
        series = (self._active_schedule() or {}).get("series", {})
        for series_id in self.selected_series:
            for event in (series.get(series_id) or {}).get("events", []):
                try:
                    start = date.fromisoformat(event["start_date"])
                    end = date.fromisoformat(event["end_date"])
                except (KeyError, TypeError, ValueError):
                    continue
                if start - timedelta(days=1) <= today <= end:
                    return True
        return False

    async def async_fetch_remote(self, force: bool = False) -> bool:
        """Fetch, validate and adopt the remote schedule.

        Returns True when a new schedule was adopted. Never raises: every failure
        path keeps whatever copy is already in use.
        """
        if not self.remote_enabled and not force:
            return False

        url = self.remote_url
        headers = {}
        etag = (self._cache or {}).get("etag")
        if etag and not force:
            headers["If-None-Match"] = etag

        try:
            session = async_get_clientsession(self.hass)
            response = await session.get(
                url,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=FETCH_TIMEOUT_SECONDS),
            )
            if response.status == 304:
                _LOGGER.debug("Remote schedule unchanged (304)")
                await self._async_record_fetch()
                return False
            if response.status != 200:
                _LOGGER.warning(
                    "Remote schedule fetch returned HTTP %s from %s",
                    response.status,
                    url,
                )
                return False
            raw = await response.text()
            new_etag = response.headers.get("ETag")
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            _LOGGER.warning("Remote schedule fetch failed (%s) — keeping current copy", err)
            return False

        try:
            payload = json.loads(raw)
        except ValueError as err:
            _LOGGER.warning("Remote schedule is not valid JSON (%s) — rejected", err)
            return False

        # Stale-but-valid is fine at runtime; structurally broken is not.
        errors, _warnings = validate_schedule(payload, require_future_events=False)
        if errors:
            _LOGGER.warning(
                "Remote schedule rejected — %d validation error(s), first: %s",
                len(errors),
                errors[0],
            )
            return False

        current = self._active_schedule()
        new_at = _schedule_timestamp(payload)
        current_at = _schedule_timestamp(current) if current else None

        if current is not None:
            if payload == current:
                # Reachable when the ETag misses — a forced refresh, or a changed
                # validator over identical content. Nothing to adopt.
                _LOGGER.debug("Remote schedule is identical to the copy in use")
                await self._async_record_fetch(new_etag)
                return False

            if new_at and current_at and new_at <= current_at:
                _LOGGER.warning(
                    "Remote schedule is not newer than the copy in use "
                    "(remote %s, in use %s) — keeping current copy. Content differs, "
                    "so last_updated was probably not bumped when it was published",
                    payload.get("last_updated"),
                    current.get("last_updated"),
                )
                await self._async_record_fetch(new_etag)
                return False

        self._cache = {
            "etag": new_etag,
            "last_fetch": dt_util.now().isoformat(),
            "schedule": payload,
        }
        await self._store.async_save(self._cache)
        _LOGGER.info(
            "Adopted remote schedule version %s (updated %s)",
            payload.get("version"),
            payload.get("last_updated"),
        )
        return True

    async def _async_record_fetch(self, etag: str | None = None) -> None:
        """Mark a successful check so it isn't repeated every hour.

        The validator is stored even when the payload wasn't adopted, so a copy
        already judged not-newer answers 304 next time instead of downloading again.
        """
        if self._cache is None:
            self._cache = {}
        self._cache["last_fetch"] = dt_util.now().isoformat()
        if etag:
            self._cache["etag"] = etag
        await self._store.async_save(self._cache)

    def _session_start_str(self, session_val: Any) -> str | None:
        """Extract start time string from session value — supports string or {start, end} dict."""
        if isinstance(session_val, dict):
            return session_val.get("start")
        return session_val

    def _parse_session_start(self, session_val: Any) -> datetime | None:
        """Parse a session start into an aware UTC datetime, or None if unusable."""
        start_str = self._session_start_str(session_val)
        if not start_str:
            return None
        try:
            parsed = datetime.fromisoformat(start_str)
        except (ValueError, TypeError):
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed

    async def async_tick(self, now: datetime) -> None:
        """Every minute: move session states on, and ask a source when one is due.

        Nothing is requested unless a session is close to its possible end.
        """
        if self._ticking or not self.data:
            return
        self._ticking = True
        try:
            now = dt_util.utcnow()
            self.live.forget(now)
            for series_id, data in self.data.items():
                raw = data.get("sessions") or {}
                if key := self.live.due(series_id, raw, now):
                    await self.live.ask(series_id, raw, key, now)
            schedule = self._active_schedule()
            if schedule and (data := self._process_schedule(schedule)) != self.data:
                self.async_set_updated_data(data)
        finally:
            self._ticking = False

    def _process_schedule(self, schedule: dict) -> dict[str, Any]:
        """Process schedule data and find next/current event for each selected series."""
        now = datetime.now(timezone.utc)
        today = now.date()
        result = {}

        for series_id in self.selected_series:
            series_data = schedule.get("series", {}).get(series_id)
            if not series_data:
                _LOGGER.warning("Series '%s' not found in schedule", series_id)
                continue

            # Malformed data for one series must not take the others offline.
            try:
                event_data = self._find_event(series_data["events"], now, today, series_id)

                if event_data is None:
                    result[series_id] = {
                        "series_name": series_data["name"],
                        "series_short": series_data["short_name"],
                        "series_logo": series_data.get("logo", ""),
                        "series_color": series_data.get("color", "#000000"),
                        "event_name": "Season Complete",
                        "track_name": "N/A",
                        "location": "N/A",
                        "flag": "",
                        "round": 0,
                        "start_date": "",
                        "end_date": "",
                        "sessions": {},
                        "days_until": -1,
                        "next_session": None,
                        "next_session_time": None,
                        "event_state": "complete",
                    }
                    continue

                event, event_state = event_data
                start_date_str = event["start_date"]
                end_date_str = event["end_date"]
                start_date = datetime.fromisoformat(start_date_str).date()
                end_date = datetime.fromisoformat(end_date_str).date()

                days_until = (start_date - today).days
                if today > end_date:
                    days_until = -1
                elif today >= start_date or in_window(event.get("live_window"), now):
                    days_until = 0

                if self.days_filter > 0 and days_until > self.days_filter:
                    continue

                next_session_name, next_session_time = self._find_next_session(
                    event.get("sessions", {}), now
                )

                result[series_id] = {
                    "series_name": series_data["name"],
                    "series_short": series_data["short_name"],
                    "series_logo": series_data.get("logo", ""),
                    "series_color": series_data.get("color", "#000000"),
                    "event_name": event["name"],
                    "track_name": event["track"],
                    "location": event["location"],
                    "flag": event.get("flag", ""),
                    "round": event["round"],
                    "start_date": start_date_str,
                    "end_date": end_date_str,
                    "calendar_status": event.get("status"),
                    "sessions": (sessions := self.live.describe(
                        series_id, event.get("sessions", {}), now, event.get("live_window")
                    )),
                    "live_session": next(
                        (k for k, s in sessions.items() if s["state"] == "live"),
                        RALLY if in_window(event.get("live_window"), now) else None,
                    ),
                    "days_until": days_until,
                    "next_session": next_session_name,
                    "next_session_time": next_session_time,
                    "event_state": event_state,
                }
            except (KeyError, ValueError, TypeError, AttributeError) as err:
                _LOGGER.warning(
                    "Skipping series '%s' — malformed schedule data: %s", series_id, err
                )

        return result

    def _find_event(
        self, events: list, now: datetime, today: date, series_id: str = ""
    ) -> tuple[dict, str] | None:
        """Find the relevant event."""
        for event in events:
            start = datetime.fromisoformat(event["start_date"]).date()
            end = datetime.fromisoformat(event["end_date"]).date()
            sessions = event.get("sessions", {})
            window = event.get("live_window")
            states = [self.live.state(series_id, sessions, key, now, window) for key in sessions]
            if in_window(window, now):
                states.append("live")
            # Far from UTC a session can run outside the event's own dates.
            if "live" in states or start <= today <= end:
                all_done = bool(states) and all(state == "finished" for state in states)

                if all_done:
                    if today <= end:
                        return event, "complete_today"
                    return None
                return event, "active"

        future = [
            e for e in events
            if datetime.fromisoformat(e["end_date"]).date() >= today
            and datetime.fromisoformat(e["start_date"]).date() > today
        ]
        if not future:
            return None

        future.sort(key=lambda e: datetime.fromisoformat(e["start_date"]).date())
        return future[0], "upcoming"

    def _find_next_session(
        self, sessions: dict, now: datetime
    ) -> tuple[str | None, str | None]:
        """Find the next upcoming session."""
        if not sessions:
            return None, None

        upcoming = []
        for session_name, session_val in sessions.items():
            session_dt = self._parse_session_start(session_val)
            if session_dt is not None and session_dt > now:
                upcoming.append((session_dt, session_name))

        if not upcoming:
            return None, None

        upcoming.sort(key=lambda x: x[0])
        next_dt, next_name = upcoming[0]
        readable_name = next_name.replace("_", " ").title()
        return readable_name, next_dt.isoformat()
