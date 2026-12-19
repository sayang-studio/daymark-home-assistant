"""The picture of a deck's next moment, drawn by the server (`/api/v1/next.png`)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import DaymarkError
from .coordinator import DaymarkConfigEntry, DaymarkCoordinator
from .entity import DaymarkEntity, add_for_decks

PARALLEL_UPDATES = 0
WIDTH, HEIGHT = 800, 480


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaymarkConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a picture for every deck."""
    add_for_decks(
        entry,
        async_add_entities,
        lambda coordinator, deck: [DaymarkPicture(hass, coordinator, deck)],
    )


class DaymarkPicture(DaymarkEntity, ImageEntity):
    """Fetched when someone looks at it, and again once its words have changed."""

    _attr_content_type = "image/png"

    def __init__(self, hass: HomeAssistant, coordinator: DaymarkCoordinator, deck_id: str) -> None:
        """Remember what the picture says, to know when it changes."""
        DaymarkEntity.__init__(self, coordinator, deck_id, "next_picture")
        ImageEntity.__init__(self, hass)
        self._bytes: bytes | None = None
        self._says = self._words()
        self._attr_image_last_updated = dt_util.utcnow()

    def _words(self) -> tuple[Any, ...] | None:
        if not (deck := self.deck):
            return None
        coming = deck.next or {}
        return (deck.name, *(coming.get(k) for k in ("id", "headline", "at", "words")))

    @callback
    def _handle_coordinator_update(self) -> None:
        if (words := self._words()) != self._says:
            self._says = words
            self._bytes = None
            self._attr_image_last_updated = dt_util.utcnow()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        """The picture, or nothing when the server can't draw one now."""
        if self._bytes is None:
            says = self._says
            try:
                picture = await self.coordinator.client.next_picture(self._deck_id, WIDTH, HEIGHT)
            except DaymarkError:
                return None
            if says != self._says:  # Changed while it was drawn: shown once, not kept.
                return picture
            self._bytes = picture
        return self._bytes
