"""Adding Daymark, a new token for an old entry, and the interval."""

from collections.abc import Callable
from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.daymark.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import SERVER, TOKEN


async def add(hass: HomeAssistant, url: str = SERVER, token: str = TOKEN) -> Any:
    """Fill the form in."""
    form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert form["type"] is FlowResultType.FORM and not form["errors"]
    return await hass.config_entries.flow.async_configure(
        form["flow_id"], {"url": url, "token": token}
    )


async def test_adds_a_server(hass: HomeAssistant, server: Callable[..., None]) -> None:
    result = await add(hass, "daymark.example.com/app", f" {TOKEN} ")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "daymark.example.com"
    assert result["data"] == {"url": SERVER, "token": TOKEN}


@pytest.mark.parametrize(
    ("answers", "errors"),
    [
        ({"status": 401}, {"token": "invalid_auth"}),
        ({"status": 500}, {"base": "cannot_connect"}),
        ({"health": {"status": "ok"}}, {"base": "cannot_connect"}),
    ],
)
async def test_says_what_is_wrong_then_goes_on(
    hass: HomeAssistant,
    server: Callable[..., None],
    answers: dict[str, Any],
    errors: dict[str, str],
) -> None:
    server(**answers)
    result = await add(hass)
    assert result["errors"] == errors
    server()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": SERVER, "token": TOKEN}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_sends_no_token_to_something_else(
    hass: HomeAssistant, server: Callable[..., None], aioclient_mock: AiohttpClientMocker
) -> None:
    server(health={"status": "ok"})
    await add(hass)
    assert [call[1].path for call in aioclient_mock.mock_calls] == ["/api/health"]


@pytest.mark.parametrize(
    ("url", "error"),
    [("http://daymark.example.com", "needs_https"), ("ftp://example.com", "invalid_url")],
)
async def test_refuses_an_address(hass: HomeAssistant, url: str, error: str) -> None:
    assert (await add(hass, url))["errors"] == {"url": error}


async def test_the_same_server_and_token_once(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    result = await add(hass)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "already_configured")


async def test_a_new_token(
    hass: HomeAssistant, entry: MockConfigEntry, server: Callable[..., None]
) -> None:
    form = await entry.start_reauth_flow(hass)
    server(status=401)
    form = await hass.config_entries.flow.async_configure(form["flow_id"], {"token": "dmk_bad"})
    assert form["errors"] == {"token": "invalid_auth"}
    server()
    done = await hass.config_entries.flow.async_configure(form["flow_id"], {"token": "dmk_new"})
    await hass.async_block_till_done()
    assert done["reason"] == "reauth_successful"
    assert entry.data == {"url": SERVER, "token": "dmk_new"}


async def test_the_interval(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert entry.runtime_data.update_interval.total_seconds() == 15 * 60
    form = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(form["flow_id"], {"interval": 60})
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval.total_seconds() == 60 * 60
