"""Set up Braai with a key from braai.ai, and pick sensors to send."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_API_KEY
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import BraaiAuthError, BraaiClient, BraaiError
from .const import CONF_MEAT_SENSORS, CONF_PIT_SENSOR, DOMAIN, KEY_SETTINGS_URL, MAX_MEAT_SENSORS

KEY_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_API_KEY): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
    }
)


async def _check_key(flow: ConfigFlow, key: str) -> tuple[dict[str, Any] | None, dict[str, str]]:
    client = BraaiClient(async_get_clientsession(flow.hass), key)
    try:
        state = await client.async_get_state()
    except BraaiAuthError:
        return None, {"base": "invalid_auth"}
    except BraaiError:
        return None, {"base": "cannot_connect"}
    return state, {}


class BraaiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Paste the Home Assistant key from Braai's Thermometers page."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            key = user_input[CONF_API_KEY].strip()
            state, errors = await _check_key(self, key)
            if state is not None:
                await self.async_set_unique_id(state["key"]["tokenId"])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Braai ({state['key']['label']})",
                    data={CONF_API_KEY: key},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=KEY_SCHEMA,
            errors=errors,
            description_placeholders={"settings_url": KEY_SETTINGS_URL},
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            key = user_input[CONF_API_KEY].strip()
            state, errors = await _check_key(self, key)
            if state is not None:
                # A new key is a new box row in Braai, so its id changes. Move this entry to the
                # new id, so adding the same key again is caught as a duplicate.
                reauth_entry = self._get_reauth_entry()
                token_id = state["key"]["tokenId"]
                other = self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, token_id)
                if other is not None and other.entry_id != reauth_entry.entry_id:
                    return self.async_abort(reason="already_configured")
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    unique_id=token_id,
                    data_updates={CONF_API_KEY: key},
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=KEY_SCHEMA,
            errors=errors,
            description_placeholders={"settings_url": KEY_SETTINGS_URL},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> BraaiOptionsFlow:
        return BraaiOptionsFlow()


class BraaiOptionsFlow(OptionsFlow):
    """Pick which temperature sensors Home Assistant sends to Braai. All optional."""

    def _own_entities(self) -> set[str]:
        registry = er.async_get(self.hass)
        return {entry.entity_id for entry in registry.entities.values() if entry.platform == DOMAIN}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            meat = list(dict.fromkeys(user_input.get(CONF_MEAT_SENSORS) or []))
            pit = user_input.get(CONF_PIT_SENSOR) or None
            own = self._own_entities()
            if any(entity_id in own for entity_id in [*meat, pit]):
                errors["base"] = "own_sensor"
            elif len(meat) > MAX_MEAT_SENSORS:
                errors[CONF_MEAT_SENSORS] = "too_many_probes"
            elif pit and pit in meat:
                errors[CONF_PIT_SENSOR] = "pit_is_probe"
            else:
                options: dict[str, Any] = {CONF_MEAT_SENSORS: meat}
                if pit:
                    options[CONF_PIT_SENSOR] = pit
                return self.async_create_entry(data=options)

        current = user_input or self.config_entry.options
        # Braai's own sensors show what Braai already has; offering them would loop.
        exclude = sorted(self._own_entities())
        temperature = EntitySelectorConfig(
            domain="sensor", device_class=SensorDeviceClass.TEMPERATURE, exclude_entities=exclude
        )
        pit_default = current.get(CONF_PIT_SENSOR)
        schema = vol.Schema(
            {
                vol.Optional(CONF_MEAT_SENSORS, default=list(current.get(CONF_MEAT_SENSORS, []))): EntitySelector(
                    EntitySelectorConfig(
                        domain="sensor",
                        device_class=SensorDeviceClass.TEMPERATURE,
                        multiple=True,
                        exclude_entities=exclude,
                    )
                ),
                (vol.Optional(CONF_PIT_SENSOR, description={"suggested_value": pit_default})): EntitySelector(
                    temperature
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
