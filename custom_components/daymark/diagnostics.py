"""What to send with a bug report: counts and settings, never the token or anyone's words."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_TOKEN, CONF_URL
from homeassistant.core import HomeAssistant

from .coordinator import DaymarkConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: DaymarkConfigEntry
) -> dict[str, Any]:
    """The entry without its secrets, and the shape of its decks."""
    coordinator = entry.runtime_data
    return {
        "entry": async_redact_data(dict(entry.data), {CONF_TOKEN, CONF_URL}),
        "options": dict(entry.options),
        "last_update_success": coordinator.last_update_success,
        "decks": [
            {
                "moments": len(deck.events),
                "repeating": sum(1 for event in deck.events if event.get("repeat")),
                "hidden": sum(1 for event in deck.events if not event.get("visible", True)),
                "surprises": sum(1 for event in deck.events if event.get("reveal")),
                "days_left": deck.next["days"] if deck.next else None,
            }
            for deck in coordinator.data.values()
        ],
    }
