"""Config flow : une seule entrée, seuil d'alerte en options."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback

from .const import CONF_THRESHOLD_DAYS, DEFAULT_THRESHOLD_DAYS, DOMAIN


class FridgeManagerConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="Fridge Manager", data={})
        return self.async_show_form(step_id="user")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return FridgeManagerOptionsFlow()


class FridgeManagerOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_THRESHOLD_DAYS, DEFAULT_THRESHOLD_DAYS)
        schema = vol.Schema({vol.Required(CONF_THRESHOLD_DAYS, default=current): vol.All(int, vol.Range(min=1, max=90))})
        return self.async_show_form(step_id="init", data_schema=schema)
