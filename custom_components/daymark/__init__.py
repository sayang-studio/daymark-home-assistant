"""Daymark in Home Assistant: every deck's next moment, the days left, its calendar and picture."""

from __future__ import annotations

from homeassistant.const import CONF_TOKEN, CONF_URL, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import DaymarkClient
from .const import DOMAIN
from .coordinator import DaymarkConfigEntry, DaymarkCoordinator
from .entity import device_key

PLATFORMS = [Platform.CALENDAR, Platform.IMAGE, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: DaymarkConfigEntry) -> bool:
    """Read the decks, then add their entities."""
    client = DaymarkClient(
        async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_TOKEN]
    )
    coordinator = DaymarkCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    @callback
    def tidy_devices() -> None:
        """Follow renamed decks, and remove those that are gone."""
        registry = dr.async_get(hass)
        decks = {device_key(entry.entry_id, d.id): d for d in coordinator.data.values()}
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            key = next((i[1] for i in device.identifiers if i[0] == DOMAIN), None)
            if key not in decks:
                registry.async_update_device(device.id, remove_config_entry_id=entry.entry_id)
            elif device.name != decks[key].name or device.configuration_url != decks[key].url:
                registry.async_update_device(
                    device.id, name=decks[key].name, configuration_url=decks[key].url
                )

    tidy_devices()
    # Before the platforms' listeners, so a deck that comes back gets a fresh device.
    entry.async_on_unload(coordinator.async_add_listener(tidy_devices))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DaymarkConfigEntry) -> bool:
    """Take the entities away."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
