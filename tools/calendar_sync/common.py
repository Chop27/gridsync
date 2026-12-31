"""Shared helpers: HTTP, text extraction, dates, venues."""
from __future__ import annotations

import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

USER_AGENT = "GridSync-calendar/1.0 (open-source Home Assistant integration)"
UTC = timezone.utc
MONTHS = {
    m: i + 1
    for i, m in enumerate(
        "jan feb mar apr may jun jul aug sep oct nov dec".split()
    )
}


class SourceError(Exception):
    """The source could not be read, or did not look the way it should."""


class NotPublished(SourceError):
    """The source has no calendar for this season (yet)."""


def fetch(url: str, tries: int = 3) -> str:
    """GET a page. Refusals (4xx) are final; server and network errors retry."""
    request = urllib.request.Request(
        urllib.parse.quote(url, safe=":/?&=%-._~"), headers={"User-Agent": USER_AGENT}
    )
    error = ""
    for attempt in range(tries):
        if attempt:
            time.sleep(3 * attempt)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                time.sleep(0.3)
                return response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as err:
            error = f"HTTP {err.code}"
            if err.code < 500:
                break
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            error = str(getattr(err, "reason", err))
    raise SourceError(f"{url}: {error}")


def page_text(raw: str) -> str:
    """Visible text of a page, whitespace collapsed."""
    raw = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()


def month(name: str) -> int:
    """Month number from an English month name or abbreviation."""
    try:
        return MONTHS[name[:3].lower()]
    except KeyError:
        raise SourceError(f"unknown month {name!r}") from None


def iso(moment: datetime) -> str:
    """UTC instant in the format the schedule file uses."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:00Z")


def parse_iso(value: str) -> datetime:
    """Parse an instant written by iso()."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


FLAGS = {
    "Abu Dhabi": "🇦🇪", "Australia": "🇦🇺", "Austria": "🇦🇹", "Azerbaijan": "🇦🇿",
    "Bahrain": "🇧🇭", "Belgium": "🇧🇪", "Brazil": "🇧🇷", "Canada": "🇨🇦",
    "China": "🇨🇳", "France": "🇫🇷", "Germany": "🇩🇪", "Great Britain": "🇬🇧",
    "Hungary": "🇭🇺", "Italy": "🇮🇹", "Japan": "🇯🇵", "Mexico": "🇲🇽",
    "Monaco": "🇲🇨", "Netherlands": "🇳🇱", "Portugal": "🇵🇹", "Qatar": "🇶🇦",
    "Saudi Arabia": "🇸🇦", "Singapore": "🇸🇬", "Spain": "🇪🇸", "Turkey": "🇹🇷",
    "Türkiye": "🇹🇷", "UAE": "🇦🇪", "United Arab Emirates": "🇦🇪",
    "United Kingdom": "🇬🇧", "UK": "🇬🇧", "USA": "🇺🇸", "United States": "🇺🇸",
    "Chile": "🇨🇱", "Croatia": "🇭🇷", "Estonia": "🇪🇪", "Finland": "🇫🇮", "Greece": "🇬🇷",
    "Kenya": "🇰🇪", "Paraguay": "🇵🇾", "Sweden": "🇸🇪",
    "Las Vegas": "🇺🇸", "Miami": "🇺🇸",  # as formula1.com names them
}


def flag(country: str) -> str:
    """Flag emoji for a country name; a chequered flag when unknown."""
    return FLAGS.get(country.strip(), "🏁")


# Matched against the event's address or name, first hit wins:
# key -> (track, location, country, IANA zone)
VENUES = {
    "qatar": ("Lusail International Circuit", "Lusail", "Qatar", "Asia/Qatar"),
    "imola": ("Autodromo Enzo e Dino Ferrari", "Imola", "Italy", "Europe/Rome"),
    "silverstone": ("Silverstone Circuit", "Silverstone", "United Kingdom", "Europe/London"),
    "spa": ("Circuit de Spa-Francorchamps", "Stavelot", "Belgium", "Europe/Brussels"),
    "lone-star": ("Circuit of the Americas", "Austin", "USA", "America/Chicago"),
    "24-hours-of-le-mans": ("Circuit de la Sarthe", "Le Mans", "France", "Europe/Paris"),
    "sao-paulo": ("Autódromo José Carlos Pace", "São Paulo", "Brazil", "America/Sao_Paulo"),
    "fuji": ("Fuji Speedway", "Oyama", "Japan", "Asia/Tokyo"),
    "bahrain": ("Bahrain International Circuit", "Sakhir", "Bahrain", "Asia/Bahrain"),
    "monza": ("Autodromo Nazionale Monza", "Monza", "Italy", "Europe/Rome"),
    "barcelona": ("Circuit de Barcelona-Catalunya", "Montmeló", "Spain", "Europe/Madrid"),
    "castellet": ("Circuit Paul Ricard", "Le Castellet", "France", "Europe/Paris"),
    "paul-ricard": ("Circuit Paul Ricard", "Le Castellet", "France", "Europe/Paris"),
    "portimao": ("Autódromo Internacional do Algarve", "Portimão", "Portugal", "Europe/Lisbon"),
    "brands-hatch": ("Brands Hatch", "West Kingsdown", "United Kingdom", "Europe/London"),
    "misano": ("Misano World Circuit", "Misano Adriatico", "Italy", "Europe/Rome"),
    "magny-cours": ("Circuit de Nevers Magny-Cours", "Magny-Cours", "France", "Europe/Paris"),
    "nurburgring": ("Nürburgring", "Nürburg", "Germany", "Europe/Berlin"),
    "zandvoort": ("Circuit Zandvoort", "Zandvoort", "Netherlands", "Europe/Amsterdam"),
    "budapest": ("Hungaroring", "Budapest", "Hungary", "Europe/Budapest"),
    "st-petersburg": ("Streets of St. Petersburg", "St. Petersburg, Florida", "USA", "America/New_York"),
    "phoenix": ("Phoenix Raceway", "Avondale, Arizona", "USA", "America/Phoenix"),
    "arlington": ("Streets of Arlington", "Arlington, Texas", "USA", "America/Chicago"),
    "barber": ("Barber Motorsports Park", "Birmingham, Alabama", "USA", "America/Chicago"),
    "long-beach": ("Streets of Long Beach", "Long Beach, California", "USA", "America/Los_Angeles"),
    "kansas": ("Kansas Speedway", "Kansas City, Kansas", "USA", "America/Chicago"),
    "indianapolis-500": ("Indianapolis Motor Speedway", "Indianapolis, Indiana", "USA", "America/Indiana/Indianapolis"),
    "indianapolis": ("Indianapolis Motor Speedway Road Course", "Indianapolis, Indiana", "USA", "America/Indiana/Indianapolis"),
    "detroit": ("Streets of Detroit", "Detroit, Michigan", "USA", "America/Detroit"),
    "wwtr": ("World Wide Technology Raceway", "Madison, Illinois", "USA", "America/Chicago"),
    "road-america": ("Road America", "Elkhart Lake, Wisconsin", "USA", "America/Chicago"),
    "mid-ohio": ("Mid-Ohio Sports Car Course", "Lexington, Ohio", "USA", "America/New_York"),
    "portland": ("Portland International Raceway", "Portland, Oregon", "USA", "America/Los_Angeles"),
    "markham": ("Streets of Markham", "Markham, Ontario", "Canada", "America/Toronto"),
    "milwaukee": ("Milwaukee Mile", "West Allis, Wisconsin", "USA", "America/Chicago"),
    "laguna-seca": ("WeatherTech Raceway Laguna Seca", "Monterey, California", "USA", "America/Los_Angeles"),
}


def venue(slug: str) -> tuple[str, str, str, str] | None:
    """Look an event address up in VENUES."""
    folded = slug.lower().replace("ü", "u").replace("ã", "a")
    return next((v for k, v in VENUES.items() if k in folded), None)
