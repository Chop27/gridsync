"""GridSync Motorsport Tracker Integration."""
from __future__ import annotations

from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers.event import async_track_time_interval

from .const import SERVICE_REFRESH_SCHEDULE
from .coordinator import GridSyncCoordinator
from .logos import async_register_logos

DOMAIN = "gridsync"
PLATFORMS = [Platform.SENSOR]
SCAN_INTERVAL = timedelta(hours=1)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up GridSync from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    await async_register_logos(hass)

    coordinator = GridSyncCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    entry.async_on_unload(
        async_track_time_interval(hass, coordinator.async_tick, timedelta(minutes=1))
    )

    _async_register_services(hass)

    return True


def _async_register_services(hass: HomeAssistant) -> None:
    """Register the refresh service once, regardless of entry count."""
    if hass.services.has_service(DOMAIN, SERVICE_REFRESH_SCHEDULE):
        return

    async def _handle_refresh(_call: ServiceCall) -> None:
        """Fetch the remote schedule now, without waiting for the next check."""
        for coordinator in hass.data.get(DOMAIN, {}).values():
            await coordinator.async_fetch_remote(force=True)
            # Not async_request_refresh(): that debounces, and a hand-invoked
            # action should update the entities immediately.
            await coordinator.async_refresh()

    hass.services.async_register(DOMAIN, SERVICE_REFRESH_SCHEDULE, _handle_refresh)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
        if not hass.data[DOMAIN]:
            hass.services.async_remove(DOMAIN, SERVICE_REFRESH_SCHEDULE)
    return unload_ok


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle options update — reload the config entry."""
    await hass.config_entries.async_reload(entry.entry_id)
