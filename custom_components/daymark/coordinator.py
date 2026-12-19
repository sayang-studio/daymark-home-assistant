"""Reads every deck and its next moment at an interval, once for all entities."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import DaymarkAuthError, DaymarkClient, DaymarkError, DaymarkMissingError
from .const import CONF_INTERVAL, DEFAULT_INTERVAL, DOMAIN
from .moments import midnight_after

_LOGGER = logging.getLogger(__name__)

# At most this many decks are asked about at once, so a home server isn't flooded.
PARALLEL = 4
# Asked this long after a moment or a midnight, and never sooner again than the second.
JUST_AFTER = timedelta(seconds=5)
SOONEST = timedelta(minutes=1)

type DaymarkConfigEntry = ConfigEntry[DaymarkCoordinator]


@dataclass(frozen=True)
class DeckData:
    """A deck, and what is next in it."""

    id: str
    name: str
    url: str
    events: list[dict[str, Any]]
    next: dict[str, Any] | None
    # Whether the deck drops moments once their day is over.
    hide_past: bool


def until_change(decks: list[DeckData], now: datetime, interval: timedelta) -> timedelta:
    """How long to wait: the interval, or less when a moment or its midnight comes first."""
    changes = []
    for deck in decks:
        if deck.next:
            changes.append(datetime.fromisoformat(deck.next["at"]))
            try:
                changes.append(midnight_after(now, ZoneInfo(deck.next["timeZone"])))
            except ZoneInfoNotFoundError:
                continue
    return min([interval, *(max(at - now + JUST_AFTER, SOONEST) for at in changes)])


class DaymarkCoordinator(DataUpdateCoordinator[dict[str, DeckData]]):
    """The decks by id, without archived ones."""

    config_entry: DaymarkConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: DaymarkConfigEntry, client: DaymarkClient
    ) -> None:
        """Poll as often as the entry's options say."""
        self._interval = timedelta(minutes=entry.options.get(CONF_INTERVAL, DEFAULT_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=self._interval,
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, DeckData]:
        limit = asyncio.Semaphore(PARALLEL)

        async def read(deck: dict[str, Any]) -> DeckData | None:
            async with limit:
                try:
                    coming = await self.client.next(deck["id"])
                except DaymarkMissingError:  # Deleted since the list was read.
                    return None
            return DeckData(
                id=deck["id"],
                name=deck["name"],
                url=f"{self.client.origin}/d/{deck.get('slug') or deck['id']}",
                events=deck["events"],
                next=coming,
                hide_past=deck.get("afterDay") == "hide",
            )

        try:
            decks = [deck for deck in await self.client.decks() if not deck.get("archived")]
            found = await asyncio.gather(*(read(deck) for deck in decks))
        except DaymarkAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except DaymarkError as err:
            raise UpdateFailed(str(err)) from err
        there = [deck for deck in found if deck]
        self.update_interval = until_change(there, dt_util.utcnow(), self._interval)
        return {deck.id: deck for deck in there}
