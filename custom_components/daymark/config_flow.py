"""Setting Daymark up in Home Assistant: the server's address and an access token."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_TOKEN, CONF_URL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    DaymarkAuthError,
    DaymarkClient,
    DaymarkError,
    InsecureAddressError,
    InvalidAddressError,
    server_origin,
)
from .const import CONF_INTERVAL, DEFAULT_INTERVAL, DOMAIN, MAX_INTERVAL, MIN_INTERVAL
from .coordinator import DaymarkConfigEntry

TOKEN = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
SERVER = vol.Schema({vol.Required(CONF_URL): TextSelector(), vol.Required(CONF_TOKEN): TOKEN})
# Home Assistant allows no addresses in the translations themselves.
EXAMPLE = "https://daymark.example.com"
NEW_TOKEN = vol.Schema({vol.Required(CONF_TOKEN): TOKEN})


class DaymarkConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the address and the token, and try both."""

    VERSION = 1

    async def _check(self, origin: str, token: str) -> dict[str, str]:
        """Errors for the form, none when the server answers with the token's decks."""
        client = DaymarkClient(async_get_clientsession(self.hass), origin, token)
        try:
            # First without the token, so it only goes to a Daymark.
            await client.check_server()
            await client.decks()
        except DaymarkAuthError:
            return {CONF_TOKEN: "invalid_auth"}
        except DaymarkError:
            return {"base": "cannot_connect"}
        return {}

    async def _read(self, typed: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
        """The address and token as kept, and what is wrong with them."""
        try:
            origin = server_origin(typed[CONF_URL])
        except InsecureAddressError:
            return {}, {CONF_URL: "needs_https"}
        except InvalidAddressError:
            return {}, {CONF_URL: "invalid_url"}
        data = {CONF_URL: origin, CONF_TOKEN: typed[CONF_TOKEN].strip()}
        return data, await self._check(data[CONF_URL], data[CONF_TOKEN])

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Add a server."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data, errors = await self._read(user_input)
            if not errors:
                self._async_abort_entries_match(data)
                return self.async_create_entry(title=data[CONF_URL].split("://")[1], data=data)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                SERVER, {CONF_URL: (user_input or {}).get(CONF_URL, "https://daymark.fobr.dk")}
            ),
            description_placeholders={"example": EXAMPLE},
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The token stopped working."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Take a new token for the same server."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_TOKEN].strip()
            errors = await self._check(entry.data[CONF_URL], token)
            if not errors:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: token})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=NEW_TOKEN,
            description_placeholders={"server": entry.data[CONF_URL]},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: DaymarkConfigEntry) -> DaymarkOptionsFlow:
        """How often to ask the server."""
        return DaymarkOptionsFlow()


class DaymarkOptionsFlow(OptionsFlowWithReload):
    """Change the interval."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Take the minutes between two reads."""
        if user_input is not None:
            return self.async_create_entry(data={CONF_INTERVAL: int(user_input[CONF_INTERVAL])})
        minutes = NumberSelector(
            NumberSelectorConfig(
                min=MIN_INTERVAL,
                max=MAX_INTERVAL,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement="min",
            )
        )
        current = self.config_entry.options.get(CONF_INTERVAL, DEFAULT_INTERVAL)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({vol.Required(CONF_INTERVAL, default=current): minutes}),
        )
