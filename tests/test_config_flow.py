"""Config and options flow tests."""

from __future__ import annotations

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.braai.const import CONF_MEAT_SENSORS, CONF_PIT_SENSOR, DOMAIN

from .conftest import KEY, STATE_URL


async def test_user_flow_creates_entry(hass: HomeAssistant, aioclient_mock, state) -> None:
    aioclient_mock.get(STATE_URL, json=state)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: f"  {KEY} "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Braai (Home Assistant)"
    assert result["data"] == {CONF_API_KEY: KEY}
    assert result["result"].unique_id == "tok-ha"
    # The key goes in the Authorization header, never with an Origin header.
    _, _, _, headers = aioclient_mock.mock_calls[0]
    assert headers["Authorization"] == f"Bearer {KEY}"
    assert "Origin" not in headers


async def test_user_flow_bad_key(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(STATE_URL, status=401, json={"error": "unauthorized"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "nope"})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


async def test_user_flow_cannot_connect(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(STATE_URL, status=503, json={"error": "service_unavailable"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: KEY})
    assert result["errors"] == {"base": "cannot_connect"}


async def test_same_key_twice_aborts(hass: HomeAssistant, aioclient_mock, state, entry) -> None:
    entry.add_to_hass(hass)
    aioclient_mock.get(STATE_URL, json=state)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: KEY})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_replaces_key(hass: HomeAssistant, aioclient_mock, state, entry) -> None:
    entry.add_to_hass(hass)
    aioclient_mock.get(STATE_URL, json=state)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "new-key"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_API_KEY] == "new-key"


async def test_reauth_moves_entry_to_new_key_id(hass: HomeAssistant, aioclient_mock, state, entry) -> None:
    entry.add_to_hass(hass)
    new_state = {**state, "key": {**state["key"], "tokenId": "tok-new"}}
    aioclient_mock.get(STATE_URL, json=new_state)
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "new-key"})
    assert result["reason"] == "reauth_successful"
    assert entry.unique_id == "tok-new"

    # Adding the replacement key again is now caught as a duplicate.
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "new-key"})
    assert result["reason"] == "already_configured"


async def test_reauth_refuses_key_another_entry_uses(hass: HomeAssistant, aioclient_mock, state, entry) -> None:
    entry.add_to_hass(hass)
    other = MockConfigEntry(domain=DOMAIN, title="Braai 2", unique_id="tok-other", data={CONF_API_KEY: "other"})
    other.add_to_hass(hass)
    aioclient_mock.get(STATE_URL, json={**state, "key": {**state["key"], "tokenId": "tok-other"}})
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "other"})
    assert result["reason"] == "already_configured"
    assert entry.unique_id == "tok-ha"
    assert entry.data[CONF_API_KEY] != "other"


async def test_options_flow_picks_sensors(hass: HomeAssistant, aioclient_mock, state, entry) -> None:
    entry.add_to_hass(hass)
    aioclient_mock.get(STATE_URL, json=state)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_MEAT_SENSORS: ["sensor.probe_1"], CONF_PIT_SENSOR: "sensor.probe_1"},
    )
    assert result["errors"] == {CONF_PIT_SENSOR: "pit_is_probe"}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_MEAT_SENSORS: [f"sensor.probe_{i}" for i in range(9)]},
    )
    assert result["errors"] == {CONF_MEAT_SENSORS: "too_many_probes"}

    # Braai's own temperature sensors would loop back into Braai.
    from homeassistant.helpers import entity_registry as er

    own = [e.entity_id for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)]
    own_temp = next(entity_id for entity_id in own if entity_id.startswith("sensor.") and "temp" in entity_id)
    with pytest.raises(InvalidData):
        await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_MEAT_SENSORS: ["sensor.probe_1"], CONF_PIT_SENSOR: own_temp}
        )

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_MEAT_SENSORS: ["sensor.probe_1", "sensor.probe_2"], CONF_PIT_SENSOR: "sensor.grill"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_MEAT_SENSORS: ["sensor.probe_1", "sensor.probe_2"], CONF_PIT_SENSOR: "sensor.grill"}
