"""Constants for the GridSync Motorsport Tracker integration."""

DOMAIN = "gridsync"

# Config entry keys
CONF_SERIES = "series"
CONF_DAYS_FILTER = "days_filter"
CONF_REMOTE_ENABLED = "remote_enabled"
CONF_REMOTE_URL = "remote_url"

# Where the schedule is published. The bundled copy in this directory is only a
# seed — once a remote copy has been fetched and validated it takes over.
DEFAULT_REMOTE_URL = (
    "https://raw.githubusercontent.com/Chop27/gridsync/main"
    "/custom_components/gridsync/motorsport_schedule.json"
)

# Cached remote schedule, kept in .storage — never written back into this
# directory, which isn't reliably writable and gets replaced on upgrade.
STORAGE_KEY = "gridsync.schedule"
STORAGE_VERSION = 1

# How often to ask for a new schedule: daily, and more often while a selected series
# is racing, when sessions are most likely to move. Unchanged files answer 304.
FETCH_INTERVAL_HOURS = 24
FETCH_INTERVAL_RACE_HOURS = 6

FETCH_TIMEOUT_SECONDS = 30

SERVICE_REFRESH_SCHEDULE = "refresh_schedule"

# Master series registry — add new series here only.
# Supercars and BTCC are out until their calendars can be read automatically. They stay in
# motorsport_schedule.json, empty: installed versions up to 2026.12 reject a file without them.
SERIES = {
    "f1":        { "name": "Formula 1",                               "short": "F1",        "color": "#E10600" },
    "f2":        { "name": "FIA Formula 2",                           "short": "F2",        "color": "#004267" },
    "f3":        { "name": "FIA Formula 3",                           "short": "F3",        "color": "#676767" },
    "wec":       { "name": "FIA World Endurance Championship",        "short": "WEC",       "color": "#00B9FF" },
    "indycar":   { "name": "NTT IndyCar Series",                      "short": "IndyCar",   "color": "#0072BC" },
    "nascar":    { "name": "NASCAR Cup Series",                       "short": "NASCAR",    "color": "#FFD700" },
    "imsa":      { "name": "IMSA WeatherTech SportsCar Championship", "short": "IMSA",      "color": "#E51B24" },
    "wrc":       { "name": "World Rally Championship",                "short": "WRC",       "color": "#E0E0E0" },
    "nls":       { "name": "Nürburgring Langstrecken-Serie",          "short": "NLS",       "color": "#067748" },
    "gtwce":     { "name": "GT World Challenge Europe",               "short": "GTWCE",     "color": "#E31E12" },
    "elms":      { "name": "European Le Mans Series",                 "short": "ELMS",      "color": "#FF5F00" },
    "motogp":    { "name": "MotoGP World Championship",                "short": "MotoGP",    "color": "#C8102E" },
    "moto2":     { "name": "Moto2 World Championship",                 "short": "Moto2",     "color": "#F58220" },
    "moto3":     { "name": "Moto3 World Championship",                 "short": "Moto3",     "color": "#7B3FA0" },
}

# Derived — backwards compatibility for existing code in coordinator.py, sensor.py, config_flow.py
AVAILABLE_SERIES = {k: v["name"]  for k, v in SERIES.items()}
SERIES_COLORS    = {k: v["color"] for k, v in SERIES.items()}

# Sensor attribute keys
ATTR_SERIES_NAME = "series_name"
ATTR_SERIES_SHORT = "series_short"
ATTR_SERIES_COLOR = "series_color"
ATTR_SERIES_LOGO = "series_logo"
ATTR_SERIES_LOGO_URL = "series_logo_url"
ATTR_TRACK_NAME = "track_name"
ATTR_EVENT_NAME = "event_name"
ATTR_LOCATION = "location"
ATTR_FLAG = "flag"
ATTR_START_DATE = "start_date"
ATTR_END_DATE = "end_date"
ATTR_ROUND = "round"
ATTR_CALENDAR_STATUS = "calendar_status"  # confirmed, provisional, to_check or None
ATTR_SESSIONS = "sessions"
ATTR_LIVE_SESSION = "live_session"
ATTR_DAYS_UNTIL = "days_until"
ATTR_NEXT_SESSION = "next_session"
ATTR_NEXT_SESSION_TIME = "next_session_time"
ATTR_SCHEDULE_JSON = "schedule_json"

# Schedule JSON file name
SCHEDULE_FILE = "motorsport_schedule.json"

# Update interval in hours
UPDATE_INTERVAL_HOURS = 1
