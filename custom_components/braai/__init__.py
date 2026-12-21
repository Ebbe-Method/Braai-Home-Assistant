"""Braai: your BBQ cook in Home Assistant, and Home Assistant's thermometers in Braai."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import BraaiClient
from .const import DOMAIN
from .coordinator import BraaiCoordinator
from .entity import other_boxes
from .forwarder import BraaiForwarder

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]


@dataclass
class BraaiData:
    """What one Braai entry keeps while it is loaded."""

    client: BraaiClient
    coordinator: BraaiCoordinator
    forwarder: BraaiForwarder


type BraaiConfigEntry = ConfigEntry[BraaiData]


async def async_setup_entry(hass: HomeAssistant, entry: BraaiConfigEntry) -> bool:
    """Connect to Braai with the entry's grill box key."""
    client = BraaiClient(async_get_clientsession(hass), entry.data[CONF_API_KEY])
    coordinator = BraaiCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()

    forwarder = BraaiForwarder(hass, entry, client)
    entry.runtime_data = BraaiData(client=client, coordinator=coordinator, forwarder=forwarder)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def remove_gone_boxes() -> None:
        """A box removed in Braai, or paired again under a new key, leaves its old device behind."""
        if not coordinator.last_update_success:
            return
        keep = {(DOMAIN, entry.entry_id)} | {(DOMAIN, f"box_{b['tokenId']}") for b in other_boxes(coordinator.data)}
        registry = dr.async_get(hass)
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            if not device.identifiers & keep:
                registry.async_update_device(device.id, remove_config_entry_id=entry.entry_id)

    remove_gone_boxes()
    entry.async_on_unload(coordinator.async_add_listener(remove_gone_boxes))
    forwarder.async_start()
    entry.async_on_unload(forwarder.async_stop)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: BraaiConfigEntry) -> None:
    """Picked sensors changed: start over with the new list."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: BraaiConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
