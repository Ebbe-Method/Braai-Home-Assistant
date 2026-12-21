"""Polls Braai for the current cook."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BraaiAuthError, BraaiClient, BraaiError
from .const import DOMAIN, POLL_INTERVAL

_LOGGER = logging.getLogger(__name__)


class BraaiCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """One poll every 30 seconds. A failed poll keeps entities unavailable, never "idle"."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: BraaiClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=POLL_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.client.async_get_state()
        except BraaiAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except BraaiError as err:
            raise UpdateFailed(str(err)) from err
