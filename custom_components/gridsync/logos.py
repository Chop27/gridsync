"""Series logos: files named <series>.svg (or .png) in the logos folder, served by Home Assistant."""
from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import SERIES

_LOGGER = logging.getLogger(__name__)

LOGO_FOLDER = Path(__file__).parent / "logos"
LOGO_URL = "/gridsync/logos"
_REGISTERED = "gridsync_logos_registered"


async def async_register_logos(hass: HomeAssistant) -> None:
    """Serve the folder. A path can be registered only once per Home Assistant run."""
    if hass.data.get(_REGISTERED) or not await hass.async_add_executor_job(LOGO_FOLDER.is_dir):
        return
    hass.data[_REGISTERED] = True
    await hass.http.async_register_static_paths(
        [StaticPathConfig(LOGO_URL, str(LOGO_FOLDER), True)]
    )


def find_logos() -> dict[str, str]:
    """Address of each series' logo. Blocking, executor only.

    The file's time is part of the address, so a replaced logo is not taken from a
    browser's cache.
    """
    found = {}
    for series_id in SERIES:
        for suffix in (".svg", ".png"):
            path = LOGO_FOLDER / f"{series_id}{suffix}"
            try:
                changed = int(path.stat().st_mtime)
            except OSError:
                continue
            found[series_id] = f"{LOGO_URL}/{path.name}?v={changed}"
            break
    return found
