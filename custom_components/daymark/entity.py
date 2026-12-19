"""What every Daymark entity shares: its deck as a device, and entities for decks made later."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import DaymarkConfigEntry, DaymarkCoordinator, DeckData


def device_key(entry_id: str, deck_id: str) -> str:
    """A deck per entry, as two people on one server may both be members of it."""
    return f"{entry_id}_{deck_id}"


class DaymarkEntity(CoordinatorEntity[DaymarkCoordinator]):
    """An entity of one deck."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DaymarkCoordinator, deck_id: str, key: str) -> None:
        """Belong to the deck's device."""
        super().__init__(coordinator)
        self._deck_id = deck_id
        device = device_key(coordinator.config_entry.entry_id, deck_id)
        self._attr_unique_id = f"{device}_{key}"
        self._attr_translation_key = key
        deck = coordinator.data[deck_id]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device)},
            name=deck.name,
            manufacturer="Daymark",
            model="Deck",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=deck.url,
        )

    @property
    def available(self) -> bool:
        """Whether the last answer had the deck."""
        return super().available and self._deck_id in self.coordinator.data

    @property
    def deck(self) -> DeckData | None:
        """The deck as last read."""
        return self.coordinator.data.get(self._deck_id)


def add_for_decks(
    entry: DaymarkConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    make: Callable[[DaymarkCoordinator, str], Iterable[Entity]],
) -> None:
    """Add a platform's entities for every deck, now and when new ones appear."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def add_new() -> None:
        new = coordinator.data.keys() - known
        # A deck that leaves may come back (unarchived), and then needs its entities again.
        known.intersection_update(coordinator.data)
        known.update(new)
        if new:
            async_add_entities(entity for deck in new for entity in make(coordinator, deck))

    add_new()
    entry.async_on_unload(coordinator.async_add_listener(add_new))
