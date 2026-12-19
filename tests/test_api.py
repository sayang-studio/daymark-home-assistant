"""The client: which addresses it takes, and that the token goes to one server only."""

import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.daymark.api import (
    DaymarkAuthError,
    DaymarkClient,
    DaymarkError,
    DaymarkMissingError,
    InsecureAddressError,
    InvalidAddressError,
    server_origin,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .conftest import SERVER, TOKEN


@pytest.mark.parametrize(
    ("typed", "origin"),
    [
        ("daymark.example.com", "https://daymark.example.com"),
        (" https://Daymark.example.com/app/ ", "https://daymark.example.com"),
        ("https://daymark.example.com:8443/x?y=1", "https://daymark.example.com:8443"),
        ("192.168.1.20:3000", "http://192.168.1.20:3000"),
        ("http://daymark.local:3000", "http://daymark.local:3000"),
        ("http://daymark:3000", "http://daymark:3000"),
        ("http://[fd00::1]:3000", "http://[fd00::1]:3000"),
        ("http://0x7f000001", "http://0x7f000001"),
        ("https://192.168.1.20", "https://192.168.1.20"),
    ],
)
def test_tidies_an_address(typed: str, origin: str) -> None:
    assert server_origin(typed) == origin


@pytest.mark.parametrize(
    "typed", ["", "   ", "ftp://example.com", "https://", "a b.com", "x:99999"]
)
def test_refuses_what_is_no_address(typed: str) -> None:
    with pytest.raises(InvalidAddressError):
        server_origin(typed)


@pytest.mark.parametrize(
    "typed",
    ["http://daymark.example.com", "http://8.8.8.8", "http://134744072", "http://0x08080808"],
)
def test_refuses_plain_http_outside_the_home(typed: str) -> None:
    with pytest.raises(InsecureAddressError):
        server_origin(typed)


@pytest.mark.parametrize(
    ("status", "error"),
    [(401, DaymarkAuthError), (404, DaymarkMissingError), (302, DaymarkError), (500, DaymarkError)],
)
async def test_says_what_went_wrong(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int, error: type[Exception]
) -> None:
    aioclient_mock.get(f"{SERVER}/api/decks", status=status, json={})
    client = DaymarkClient(async_get_clientsession(hass), SERVER, TOKEN)
    with pytest.raises(error) as raised:
        await client.decks()
    assert TOKEN not in str(raised.value)


async def test_the_health_check_sends_no_token(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(
        f"{SERVER}/api/health", json={"status": "ok", "database": "ok", "storage": "ok"}
    )
    await DaymarkClient(async_get_clientsession(hass), SERVER, TOKEN).check_server()
    assert "Authorization" not in aioclient_mock.mock_calls[0][3]
