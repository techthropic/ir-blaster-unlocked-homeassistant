# SPDX-License-Identifier: GPL-3.0-or-later
"""Alta de un puente desde la interfaz."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback

from .const import CONF_BACKUP, CONF_BASE_TOPIC, DOMAIN


class IRConfigFlow(ConfigFlow, domain=DOMAIN):
    """Pide un nombre y el tópico base."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            topic = user_input[CONF_BASE_TOPIC].strip().strip("/")
            try:
                mqtt.valid_publish_topic(f"{topic}/orden")
                valid = bool(topic)
            except vol.Invalid:
                valid = False
            if valid:
                await self.async_set_unique_id(topic)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data={CONF_BASE_TOPIC: topic},
                    options={CONF_BACKUP: user_input[CONF_BACKUP]},
                )
            errors[CONF_BASE_TOPIC] = "invalid_topic"
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default="IR"): str,
                vol.Required(CONF_BASE_TOPIC, default="ir/bridge"): str,
                vol.Required(CONF_BACKUP, default=True): bool,
            }
        )
        return self.async_show_form(
            step_id="user", data_schema=self.add_suggested_values_to_schema(schema, user_input), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return IROptionsFlow()


class IROptionsFlow(OptionsFlow):
    """Opciones de un puente."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_BACKUP, True)
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema({vol.Required(CONF_BACKUP, default=current): bool})
        )
