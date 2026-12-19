"""Sensors of a deck: when its next moment is, the days left and its title."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .coordinator import DaymarkConfigEntry, DaymarkCoordinator
from .entity import DaymarkEntity, add_for_decks

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class DaymarkSensorDescription(SensorEntityDescription):
    """A sensor, and how it reads the next moment."""

    value: Callable[[dict[str, Any]], StateType | datetime]
    attributes: Callable[[dict[str, Any]], dict[str, Any]] | None = None


SENSORS = (
    DaymarkSensorDescription(
        key="next_moment",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda n: datetime.fromisoformat(n["at"]),
    ),
    DaymarkSensorDescription(
        key="days_left",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        suggested_display_precision=0,
        value=lambda n: n["days"],
        attributes=lambda n: {"words": n["words"]},
    ),
    DaymarkSensorDescription(
        key="next_title",
        value=lambda n: n["headline"],
        attributes=lambda n: {
            "eyebrow": n["eyebrow"],
            "local_date_time": n["localDateTime"],
            "time_zone": n["timeZone"],
            "covered": n["covered"],
            "url": n["url"],
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaymarkConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors of every deck."""
    add_for_decks(
        entry,
        async_add_entities,
        lambda coordinator, deck: [DaymarkSensor(coordinator, deck, d) for d in SENSORS],
    )


class DaymarkSensor(DaymarkEntity, SensorEntity):
    """One thing about a deck's next moment; unknown when nothing is still to come."""

    entity_description: DaymarkSensorDescription

    def __init__(
        self, coordinator: DaymarkCoordinator, deck_id: str, description: DaymarkSensorDescription
    ) -> None:
        """Take the sensor's name from its key."""
        super().__init__(coordinator, deck_id, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> StateType | datetime:
        """The next moment's value."""
        coming = self.deck and self.deck.next
        return self.entity_description.value(coming) if coming else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """More about the moment, for templates."""
        coming = self.deck and self.deck.next
        read = self.entity_description.attributes
        return read(coming) if coming and read else None
