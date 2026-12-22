"""What a deck looks like in Home Assistant, and how it follows the server."""

from collections.abc import Callable
from datetime import timedelta
from http import HTTPStatus
from typing import Any

from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator
from yarl import URL

from custom_components.daymark.const import DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from .conftest import PNG, SERVER, TOKEN, recorded

LISBON = "a_week_in_lisbon"


async def later(hass: HomeAssistant, freezer: Any) -> None:
    """Let the next update happen."""
    freezer.tick(timedelta(minutes=15, seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_the_sensors(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    moment = hass.states.get(f"sensor.{LISBON}_next_moment")
    assert moment.state == "2026-12-31T06:40:00+00:00"
    assert moment.attributes["device_class"] == "timestamp"
    days = hass.states.get(f"sensor.{LISBON}_days_left")
    assert (days.state, days.attributes["unit_of_measurement"]) == ("12", "d")
    assert days.attributes["words"] == "In 12 days"
    title = hass.states.get(f"sensor.{LISBON}_next_title")
    assert title.state == "Wheels up"
    assert title.attributes["time_zone"] == "Europe/Copenhagen"


async def test_a_deck_with_nothing_to_come(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    for key in ("next_moment", "days_left", "next_title"):
        assert hass.states.get(f"sensor.some_day_{key}").state == "unknown"
    assert hass.states.get("calendar.some_day_moments").state == "off"


async def test_the_calendar(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    async def titles(name: str) -> list[tuple[str, str]]:
        answer = await hass.services.async_call(
            "calendar",
            "get_events",
            {
                "entity_id": f"calendar.{name}_moments",
                "start_date_time": "2026-12-19 00:00:00",
                "end_date_time": "2027-02-28 00:00:00",
            },
            blocking=True,
            return_response=True,
        )
        return [(e["start"], e["summary"]) for e in answer[f"calendar.{name}_moments"]["events"]]

    # Without the hidden moment, and without the surprise.
    assert [t for _, t in await titles(LISBON)] == [
        "Wheels up",
        "Sunset at the miradouro",
        "Home again, with sand in every shoe",
    ]
    assert await titles("family") == [
        ("2027-01-01", "New Year"),
        ("2027-01-18T12:00:00+01:00", "Picnic"),
        ("2027-01-20T09:00:00+01:00", "Signe turns 37"),
    ]
    assert hass.states.get(f"calendar.{LISBON}_moments").attributes["message"] == "Wheels up"


async def test_the_picture(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    server: Callable[..., None],
    hass_client: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    freezer: Any,
) -> None:
    client = await hass_client()
    path = f"/api/image_proxy/image.{LISBON}_next_picture"
    for _ in range(2):
        answer = await client.get(path)
        assert answer.status == HTTPStatus.OK
        assert (answer.content_type, await answer.read()) == ("image/png", PNG)
    pictures = [c for c in aioclient_mock.mock_calls if c[1].path.endswith("next.png")]
    assert len(pictures) == 1
    assert pictures[0][3]["Authorization"] == f"Bearer {TOKEN}"

    entity = f"image.{LISBON}_next_picture"
    before = hass.states.get(entity).state
    await later(hass, freezer)
    assert hass.states.get(entity).state == before
    coming = recorded("next")
    deck = next(d for d in coming if coming[d]["deck"]["name"] == "A week in Lisbon")
    coming[deck]["next"]["words"] = "In 11 days"
    server(coming=coming)
    await later(hass, freezer)
    assert hass.states.get(entity).state != before


async def test_decks_that_come_go_and_change_name(
    hass: HomeAssistant, entry: MockConfigEntry, server: Callable[..., None], freezer: Any
) -> None:
    devices = dr.async_get(hass)

    def names() -> set[str | None]:
        return {d.name for d in dr.async_entries_for_config_entry(devices, entry.entry_id)}

    decks = recorded("decks")
    assert names() == {d["name"] for d in decks}
    lisbon, family, *rest = decks
    server([{**lisbon, "name": "Ten days in Lisbon"}, {**family, "archived": {"link": True}}])
    await later(hass, freezer)
    assert names() == {"Ten days in Lisbon"}
    assert hass.states.get("sensor.family_days_left") is None
    server([lisbon, family, *rest])
    await later(hass, freezer)
    assert names() == {d["name"] for d in decks}
    assert hass.states.get("sensor.family_days_left").state == "13"


async def test_a_server_that_is_away_and_comes_back(
    hass: HomeAssistant, entry: MockConfigEntry, server: Callable[..., None], freezer: Any
) -> None:
    server(status=500)
    await later(hass, freezer)
    assert hass.states.get(f"sensor.{LISBON}_days_left").state == "unavailable"
    # Asked again within minutes, not after the whole interval.
    assert entry.runtime_data.update_interval == timedelta(minutes=2)
    # Nothing is thrown away while it can't be asked.
    assert len(dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)) == 4
    server()
    await later(hass, freezer)
    assert hass.states.get(f"sensor.{LISBON}_days_left").state == "12"


async def test_a_request_lost_on_the_way_is_asked_again(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: Any,
) -> None:
    asked = 0

    async def lose_the_first(method: str, url: URL, data: Any) -> AiohttpClientMockResponse:
        nonlocal asked
        asked += 1
        if asked == 1:
            raise TimeoutError
        return AiohttpClientMockResponse(method, url, json=recorded("decks"))

    # Ahead of the recorded answer, which the mocker would otherwise find first.
    aioclient_mock._mocks.insert(
        0, AiohttpClientMockResponse("get", URL(f"{SERVER}/api/decks"), side_effect=lose_the_first)
    )
    await later(hass, freezer)
    assert asked == 2
    assert hass.states.get(f"sensor.{LISBON}_days_left").state == "12"


async def test_a_revoked_token_asks_for_a_new_one(
    hass: HomeAssistant, entry: MockConfigEntry, server: Callable[..., None], freezer: Any
) -> None:
    server(status=401)
    await later(hass, freezer)
    [flow] = hass.config_entries.flow.async_progress()
    assert (flow["handler"], flow["step_id"]) == (DOMAIN, "reauth_confirm")


async def test_a_deck_deleted_between_two_questions(
    hass: HomeAssistant, entry: MockConfigEntry, server: Callable[..., None], freezer: Any
) -> None:
    decks = recorded("decks")
    server([*decks, {**decks[0], "id": "gone", "name": "Gone"}])
    await later(hass, freezer)
    assert hass.states.get(f"sensor.{LISBON}_days_left").state == "12"
    assert hass.states.get("sensor.gone_days_left") is None


async def test_asks_again_as_a_moment_comes_and_after_midnight(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: Any
) -> None:
    async def wait_after(now: str) -> float:
        freezer.move_to(now)
        await entry.runtime_data.async_refresh()
        return entry.runtime_data.update_interval.total_seconds()

    assert await wait_after("2026-12-19T01:25:00+00:00") == 15 * 60
    assert await wait_after("2026-12-19T22:55:00+00:00") == 5 * 60 + 5
    assert await wait_after("2026-12-31T06:38:00+00:00") == 2 * 60 + 5
    # The server still names a moment that is over: asked again, though not at once.
    assert await wait_after("2026-12-31T06:41:00+00:00") == 60


async def test_taking_it_away(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert len(er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)) == 4 * 5
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_diagnostics_hold_no_secrets(
    hass: HomeAssistant, entry: MockConfigEntry, hass_client: ClientSessionGenerator
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    found = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert found["entry"] == {"url": "**REDACTED**", "token": "**REDACTED**"}
    assert found["decks"][0] == {
        "moments": 5,
        "repeating": 0,
        "hidden": 1,
        "surprises": 1,
        "days_left": 12,
    }
    for secret in (TOKEN, "Lisbon", "example.com"):
        assert secret not in str(found)
