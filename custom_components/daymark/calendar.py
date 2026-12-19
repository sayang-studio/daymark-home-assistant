"""A deck's moments as a calendar, worked out from the last answer."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import DaymarkConfigEntry
from .entity import DaymarkEntity, add_for_decks
from .moments import Occurrence, between, current_or_next

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaymarkConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a calendar for every deck."""
    add_for_decks(
        entry,
        async_add_entities,
        lambda coordinator, deck: [DaymarkCalendar(coordinator, deck, "moments")],
    )


def _event(one: Occurrence) -> CalendarEvent:
    return CalendarEvent(
        start=one.start,
        end=one.end,
        summary=one.summary,
        description=one.description,
        uid=one.uid,
    )


class DaymarkCalendar(DaymarkEntity, CalendarEntity):
    """The moments visitors see; a surprise comes in once it is revealed."""

    @property
    def event(self) -> CalendarEvent | None:
        """The moment happening now, or the next one."""
        if not (deck := self.deck):
            return None
        one = current_or_next(deck.events, dt_util.utcnow(), hide_past=deck.hide_past)
        return _event(one) if one else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """The moments in a span."""
        if not (deck := self.deck):
            return []
        now = dt_util.utcnow()
        found = between(deck.events, start_date, end_date, now, hide_past=deck.hide_past)
        return [_event(one) for one in found]
