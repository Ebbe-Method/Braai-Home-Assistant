"""Setup, entities, and sending temperatures."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.braai.const import CONF_MEAT_SENSORS, CONF_PIT_SENSOR
from custom_components.braai.forwarder import synthetic_address

from .conftest import INGEST_URL, STATE_URL


async def test_setup_creates_cook_and_box_entities(hass: HomeAssistant, aioclient_mock, state, entry) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    aioclient_mock.get(STATE_URL, json=state)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    assert hass.states.get("sensor.braai_cook").state == "Brisket"
    assert hass.states.get("sensor.braai_cook").attributes["url"] == "https://braai.ai/cook/cook-1"
    assert hass.states.get("sensor.braai_cook_phase").state == "cooking"
    assert hass.states.get("sensor.braai_next_step").state == "Wrap in butcher paper"
    assert hass.states.get("sensor.braai_progress").state == "25"
    assert float(hass.states.get("sensor.braai_meat_temperature").state) == 165.2
    assert hass.states.get("sensor.braai_meat_2_temperature").state == "unknown"
    assert hass.states.get("sensor.braai_ambient_temperature").state == "unknown"
    assert hass.states.get("sensor.braai_ambient_2_temperature").state == "unknown"
    assert hass.states.get("sensor.braai_ambient_3_temperature").state == "unknown"
    assert hass.states.get("sensor.braai_ambient_4_temperature").state == "unknown"
    assert hass.states.get("binary_sensor.braai_cooking").state == "on"
    assert hass.states.get("binary_sensor.braai_running_late").state == "on"
    assert hass.states.get("binary_sensor.braai_cook_waiting_to_start").state == "off"

    # The other grill box shows up as its own device. This Home Assistant's key does not.
    assert hass.states.get("binary_sensor.backyard_box_online").state == "on"
    assert float(hass.states.get("sensor.backyard_box_grill_gauge").state) == 251
    probe = hass.states.get("sensor.backyard_box_chef_iq_cq60")
    assert float(probe.state) == 164.8
    assert probe.attributes["battery"] == 90
    assert probe.attributes["ambient_f"] == 240
    assert hass.states.get("binary_sensor.home_assistant_online") is None
    # No sensors picked, so nothing is sent and the diagnostic sensor is not made.
    assert hass.states.get("sensor.braai_last_sent_to_braai") is None


async def test_removed_box_takes_its_device_along(hass: HomeAssistant, aioclient_mock, state, entry) -> None:
    aioclient_mock.get(STATE_URL, json=state)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = dr.async_get(hass)
    names = {d.name for d in dr.async_entries_for_config_entry(registry, entry.entry_id)}
    assert names == {"Braai", "Backyard box"}

    # A failed read keeps the device.
    coordinator = entry.runtime_data.coordinator
    aioclient_mock.clear_requests()
    aioclient_mock.get(STATE_URL, status=503)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert len(dr.async_entries_for_config_entry(registry, entry.entry_id)) == 2

    state["live"]["boxes"] = []
    aioclient_mock.clear_requests()
    aioclient_mock.get(STATE_URL, json=state)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert [d.name for d in dr.async_entries_for_config_entry(registry, entry.entry_id)] == ["Braai"]
    assert hass.states.get("binary_sensor.backyard_box_online") is None


async def test_probe_ambient_sensors_follow_payload(hass: HomeAssistant, aioclient_mock, state, entry) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    state["cook"]["temperatures"] = {
        "meat": {"temperatureF": 165.2, "loggedAt": "2026-12-21T17:59:00Z"},
        "ambient": {"temperatureF": 248, "loggedAt": "2026-12-21T17:59:40Z"},
        "ambient_1": {"temperatureF": 241, "loggedAt": "2026-12-21T17:58:30Z"},
        "ambient_2": {"temperatureF": 248, "loggedAt": "2026-12-21T17:59:40Z"},
        "ambient_3": {"temperatureF": 230, "loggedAt": "2026-12-21T17:57:00Z"},
        "pit": {"temperatureF": 250, "loggedAt": "2026-12-21T17:59:30Z"},
    }
    aioclient_mock.get(STATE_URL, json=state)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.braai_ambient_temperature").state) == 248
    assert float(hass.states.get("sensor.braai_ambient_2_temperature").state) == 241
    assert float(hass.states.get("sensor.braai_ambient_3_temperature").state) == 248
    assert float(hass.states.get("sensor.braai_ambient_4_temperature").state) == 230
    assert hass.states.get("sensor.braai_ambient_temperature").attributes["logged_at"] == "2026-12-21T17:59:40Z"


async def test_metric_homes_see_celsius(hass: HomeAssistant, aioclient_mock, state, entry) -> None:
    aioclient_mock.get(STATE_URL, json=state)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    meat = hass.states.get("sensor.braai_meat_temperature")
    assert meat.attributes["unit_of_measurement"] == "°C"
    assert float(meat.state) == 74.0


async def test_idle_account(hass: HomeAssistant, aioclient_mock, state, entry) -> None:
    state.update(phase="idle", cook=None)
    aioclient_mock.get(STATE_URL, json=state)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.braai_cook_phase").state == "idle"
    assert hass.states.get("sensor.braai_cook").state == "unknown"
    assert hass.states.get("binary_sensor.braai_cooking").state == "off"


async def test_refused_key_starts_reauth(hass: HomeAssistant, aioclient_mock, entry) -> None:
    aioclient_mock.get(STATE_URL, status=401, json={"error": "unauthorized"})
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]


async def test_failed_poll_is_unavailable_not_idle(hass: HomeAssistant, aioclient_mock, state, entry) -> None:
    aioclient_mock.get(STATE_URL, json=state)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    aioclient_mock.clear_requests()
    aioclient_mock.get(STATE_URL, status=503, json={"error": "service_unavailable"})
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.braai_cook_phase").state == "unavailable"


async def test_forwards_picked_sensors(hass: HomeAssistant, aioclient_mock, state) -> None:
    entry = MockConfigEntry(
        domain="braai",
        title="Braai (Home Assistant)",
        unique_id="tok-ha",
        data={"api_key": "k"},
        options={CONF_MEAT_SENSORS: ["sensor.chef_iq_probe", "sensor.kitchen"], CONF_PIT_SENSOR: "sensor.grill"},
    )
    entry.add_to_hass(hass)

    # A Bluetooth probe whose device HA knows by address, a plain sensor in Celsius, and a dead one.
    probe_entry = MockConfigEntry(domain="chefiq_ble")
    probe_entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=probe_entry.entry_id,
        connections={(dr.CONNECTION_BLUETOOTH, "ec:e3:34:aa:9e:66")},
        name="CQ60",
    )
    from homeassistant.helpers import entity_registry as er

    er.async_get(hass).async_get_or_create(
        "sensor", "chefiq_ble", "probe-1", suggested_object_id="chef_iq_probe", device_id=device.id
    )
    hass.states.async_set(
        "sensor.chef_iq_probe",
        "150.04",
        {"unit_of_measurement": "°F", "device_class": "temperature", "friendly_name": "Chef iQ tip"},
    )
    hass.states.async_set("sensor.grill", "121.1", {"unit_of_measurement": "°C", "device_class": "temperature"})
    hass.states.async_set("sensor.kitchen", "unavailable", {"unit_of_measurement": "°F"})

    aioclient_mock.get(STATE_URL, json=state)
    aioclient_mock.post(INGEST_URL, json={"status": "accepted", "cookId": "cook-1", "accepted": 2, "skipped": []})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=16))
    await hass.async_block_till_done()

    posts = [call for call in aioclient_mock.mock_calls if call[0] == "POST"]
    assert len(posts) == 1
    body = posts[0][2]
    assert body["schemaVersion"] == 2
    assert body["devices"] == [
        {
            "address": "EC:E3:34:AA:9E:66",
            "protocol": "home_assistant",
            "normalized": {
                "kind": "probe",
                "brand": "Home Assistant",
                "model": "Chef iQ tip",
                "sensors": [{"slot": "tip", "tempF": 150.0}],
            },
        },
        {
            "address": synthetic_address(entry.entry_id, "sensor.grill"),
            "protocol": "home_assistant",
            "normalized": {
                "kind": "gauge",
                "brand": "Home Assistant",
                "model": "sensor.grill",
                "sensors": [{"slot": "grill", "tempF": 250.0}],
            },
        },
    ]

    sent = hass.states.get("sensor.braai_last_sent_to_braai")
    assert sent is not None and sent.state != "unknown"
    assert sent.attributes["readings_accepted"] == 2
    assert sent.attributes["cook_id"] == "cook-1"


def test_synthetic_address_is_stable_and_local() -> None:
    first = synthetic_address("entry", "sensor.grill")
    assert first == synthetic_address("entry", "sensor.grill")
    assert first != synthetic_address("entry", "sensor.other")
    octet = int(first.split(":")[0], 16)
    assert octet & 0x02 and not octet & 0x01


async def test_sibling_keeps_its_address_when_first_probe_drops(hass: HomeAssistant, aioclient_mock, state) -> None:
    """Two probes on one device: the second never borrows the first's address."""
    from homeassistant.helpers import entity_registry as er

    entry = MockConfigEntry(
        domain="braai",
        title="Braai (Home Assistant)",
        unique_id="tok-ha",
        data={"api_key": "k"},
        options={CONF_MEAT_SENSORS: ["sensor.probe_1", "sensor.probe_2"]},
    )
    entry.add_to_hass(hass)
    hub_entry = MockConfigEntry(domain="chefiq_ble")
    hub_entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=hub_entry.entry_id,
        connections={(dr.CONNECTION_BLUETOOTH, "ec:e3:34:aa:9e:66")},
    )
    registry = er.async_get(hass)
    for n in (1, 2):
        registry.async_get_or_create(
            "sensor", "chefiq_ble", f"probe-{n}", suggested_object_id=f"probe_{n}", device_id=device.id
        )
    hass.states.async_set("sensor.probe_1", "unavailable", {"unit_of_measurement": "°F"})
    hass.states.async_set("sensor.probe_2", "140", {"unit_of_measurement": "°F", "device_class": "temperature"})

    aioclient_mock.get(STATE_URL, json=state)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Both picks are channels of one device: the live one keeps its own channel.
    devices = entry.runtime_data.forwarder.build_devices()
    assert devices == [
        {
            "address": "EC:E3:34:AA:9E:66",
            "protocol": "home_assistant",
            "normalized": {
                "kind": "probe",
                "brand": "Home Assistant",
                "model": "sensor.probe_2",
                "sensors": [{"slot": "probe2", "tempF": 140.0}],
            },
        }
    ]

    hass.states.async_set("sensor.probe_1", "120", {"unit_of_measurement": "°F", "device_class": "temperature"})
    devices = entry.runtime_data.forwarder.build_devices()
    assert devices[0]["normalized"]["sensors"] == [
        {"slot": "probe1", "tempF": 120.0},
        {"slot": "probe2", "tempF": 140.0},
    ]


async def test_never_forwards_braais_own_sensors(hass: HomeAssistant, aioclient_mock, state) -> None:
    from homeassistant.helpers import entity_registry as er

    entry = MockConfigEntry(domain="braai", title="Braai", unique_id="tok-ha", data={"api_key": "k"})
    entry.add_to_hass(hass)
    aioclient_mock.get(STATE_URL, json=state)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    own = [e.entity_id for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)]
    own_temp = next(entity_id for entity_id in own if entity_id.startswith("sensor.") and "temp" in entity_id)
    hass.config_entries.async_update_entry(entry, options={CONF_MEAT_SENSORS: [], CONF_PIT_SENSOR: own_temp})
    await hass.async_block_till_done()
    hass.states.async_set(own_temp, "250", {"unit_of_measurement": "°F", "device_class": "temperature"})
    assert entry.runtime_data.forwarder.build_devices() == []
