"""A Daymark answering from recorded files, and an entry set up against it."""

from collections.abc import Callable
from datetime import timedelta
import json
from pathlib import Path
from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.daymark import coordinator
from custom_components.daymark.const import DOMAIN
from homeassistant.core import HomeAssistant

SERVER = "https://daymark.example.com"
TOKEN = "dmk_made-up-token-for-tests"
PNG = b"\x89PNG made up"
# When the answers were recorded.
NOW = "2026-12-19T01:25:00+00:00"


def recorded(name: str) -> Any:
    """An answer of a real Daymark with fictional decks."""
    return json.loads((Path(__file__).parent / "fixtures" / f"{name}.json").read_text())


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from this folder."""


@pytest.fixture(autouse=True)
def _no_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ask again at once instead of after the pause before a second try."""
    monkeypatch.setattr(coordinator, "RETRY_PAUSE", timedelta())


@pytest.fixture
def server(aioclient_mock: AiohttpClientMocker) -> Callable[..., None]:
    """Answer as Daymark; call it to change the decks, the next moments or the status."""

    def answer(
        decks: list[dict[str, Any]] | None = None,
        coming: dict[str, Any] | None = None,
        status: int = 200,
        health: Any = None,
    ) -> None:
        aioclient_mock.clear_requests()
        aioclient_mock.get(f"{SERVER}/api/health", json=health or recorded("health"))
        if status != 200:
            body = recorded("unauthorized") if status == 401 else {}
            for path in ("decks", "v1/next", "v1/next.png"):
                aioclient_mock.get(f"{SERVER}/api/{path}", status=status, json=body)
            return
        decks = recorded("decks") if decks is None else decks
        coming = {**recorded("next"), **(coming or {})}
        aioclient_mock.get(f"{SERVER}/api/decks", json=decks)
        for deck in decks:
            url = f"{SERVER}/api/v1/next"
            found = coming.get(deck["id"])
            aioclient_mock.get(
                url,
                params={"deck": deck["id"]},
                status=200 if found else 404,
                json=found or {"error": "Not found"},
            )
            aioclient_mock.get(
                f"{url}.png",
                params={"deck": deck["id"], "width": "800", "height": "480"},
                content=PNG,
            )

    answer()
    return answer


@pytest.fixture
async def entry(hass: HomeAssistant, server: Callable[..., None], freezer: Any) -> MockConfigEntry:
    """Daymark added to Home Assistant, at the time of the recording."""
    freezer.move_to(NOW)
    entry = MockConfigEntry(
        domain=DOMAIN, title="daymark.example.com", data={"url": SERVER, "token": TOKEN}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
