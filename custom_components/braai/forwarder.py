"""Sends temperatures from Home Assistant sensors to Braai, like a grill box would.

Braai puts them on the cook that is running (or starts a planned cook when the
grill heats up, as it does for a grill box). Nothing is sent unless the user
picked sensors in the integration's options.
"""

from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfTemperature
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from .api import BraaiAuthError, BraaiClient, BraaiError, BraaiRateLimitedError
from .const import CONF_MEAT_SENSORS, CONF_PIT_SENSOR, FORWARD_INTERVAL, FORWARD_MAX_AGE, MAX_MEAT_SENSORS

_LOGGER = logging.getLogger(__name__)

MAC = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")
PROTOCOL = "home_assistant"
BRAND = "Home Assistant"

UNITS = {
    "°F": UnitOfTemperature.FAHRENHEIT,
    "°C": UnitOfTemperature.CELSIUS,
    "K": UnitOfTemperature.KELVIN,
}


def synthetic_address(entry_id: str, entity_id: str) -> str:
    """A stable, locally administered MAC-shaped id for a sensor with no Bluetooth address."""
    digest = bytearray(hashlib.sha256(f"{entry_id}:{entity_id}".encode()).digest()[:6])
    digest[0] = (digest[0] | 0x02) & 0xFE
    return ":".join(f"{byte:02X}" for byte in digest)


def temperature_f(state: State | None, now: datetime) -> float | None:
    """The sensor's temperature in Fahrenheit, or None when it has no fresh reading."""
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
        return None
    reported = getattr(state, "last_reported", None) or state.last_updated
    if now - reported > FORWARD_MAX_AGE:
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    unit = UNITS.get(state.attributes.get("unit_of_measurement", ""))
    if unit is None:
        return None
    fahrenheit = TemperatureConverter.convert(value, unit, UnitOfTemperature.FAHRENHEIT)
    # The same bounds Braai checks. A reading outside them would refuse the whole post.
    if not -50 <= fahrenheit <= 1000:
        return None
    return round(fahrenheit, 1)


@dataclass
class ForwardResult:
    """What happened on the last send, for the diagnostic sensor."""

    sent_at: datetime | None = None
    sent: int = 0
    accepted: int = 0
    cook_id: str | None = None
    status: str | None = None
    error: str | None = None
    skipped: list[dict[str, Any]] = field(default_factory=list)


class BraaiForwarder:
    """Every 15 seconds, sends the picked sensors' temperatures to Braai."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: BraaiClient) -> None:
        self.hass = hass
        self.entry = entry
        self.client = client
        self.result = ForwardResult()
        self._listeners: list[Callable[[], None]] = []
        self._unsub: Callable[[], None] | None = None
        self._paused_until: datetime | None = None
        self._busy = False

    @property
    def meat_sensors(self) -> list[str]:
        return list(self.entry.options.get(CONF_MEAT_SENSORS, []))[:MAX_MEAT_SENSORS]

    @property
    def pit_sensor(self) -> str | None:
        return self.entry.options.get(CONF_PIT_SENSOR) or None

    @property
    def enabled(self) -> bool:
        return bool(self.meat_sensors or self.pit_sensor)

    @callback
    def async_start(self) -> None:
        if self.enabled and self._unsub is None:
            self._unsub = async_track_time_interval(self.hass, self._async_tick, FORWARD_INTERVAL)

    @callback
    def async_stop(self) -> None:
        if self._unsub is not None:
            self._unsub()
            self._unsub = None

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(update)

        def remove() -> None:
            self._listeners.remove(update)

        return remove

    def _address(self, entity_id: str, used: set[str]) -> str:
        """The device's Bluetooth address when HA knows it, so picked probes match in Braai."""
        entity = er.async_get(self.hass).async_get(entity_id)
        if entity and entity.device_id:
            device = dr.async_get(self.hass).async_get(entity.device_id)
            if device:
                for kind, value in sorted(device.connections):
                    if kind not in (dr.CONNECTION_BLUETOOTH, dr.CONNECTION_NETWORK_MAC):
                        continue
                    address = dr.format_mac(value).upper()
                    if MAC.match(address) and address not in used:
                        return address
        return synthetic_address(self.entry.entry_id, entity_id)

    def _name(self, entity_id: str, state: State) -> str:
        name = str(state.attributes.get("friendly_name") or entity_id)
        return name.strip()[:64] or entity_id[:64]

    @callback
    def build_devices(self, now: datetime | None = None) -> list[dict[str, Any]]:
        """The post body's devices: one probe per meat sensor and one gauge for the pit."""
        now = now or dt_util.utcnow()
        devices: list[dict[str, Any]] = []
        sensors = [(entity_id, "probe", "tip") for entity_id in self.meat_sensors]
        if self.pit_sensor:
            sensors.append((self.pit_sensor, "gauge", "grill"))

        # Give every configured sensor its address up front, whether or not it has
        # a reading now, so a sensor never takes over a sibling's address (and
        # its history in Braai) while that sibling is unavailable.
        addresses: dict[str, str] = {}
        used: set[str] = set()
        for entity_id, _kind, _slot in sensors:
            if entity_id in addresses:
                continue
            address = self._address(entity_id, used)
            if address in used:
                continue
            used.add(address)
            addresses[entity_id] = address

        sent: set[str] = set()
        for entity_id, kind, slot in sensors:
            address = addresses.get(entity_id)
            if address is None or address in sent:
                continue
            state = self.hass.states.get(entity_id)
            value = temperature_f(state, now)
            if value is None or state is None:
                continue
            sent.add(address)
            devices.append(
                {
                    "address": address,
                    "protocol": PROTOCOL,
                    "normalized": {
                        "kind": kind,
                        "brand": BRAND,
                        "model": self._name(entity_id, state),
                        "sensors": [{"slot": slot, "tempF": value}],
                    },
                }
            )
        return devices

    async def _async_tick(self, now: datetime) -> None:
        if self._busy:
            return
        if self._paused_until and dt_util.utcnow() < self._paused_until:
            return
        devices = self.build_devices()
        if not devices:
            return
        self._busy = True
        try:
            reply = await self.client.async_send_readings(devices)
        except BraaiAuthError:
            self.result.error = "key_refused"
            self.async_stop()
            self.entry.async_start_reauth(self.hass)
        except BraaiRateLimitedError as err:
            self.result.error = "rate_limited"
            self._paused_until = dt_util.utcnow() + timedelta(seconds=err.retry_after)
        except BraaiError as err:
            self.result.error = "unreachable"
            _LOGGER.debug("Could not send temperatures to Braai: %s", err)
        else:
            skipped = reply.get("skipped")
            self.result = ForwardResult(
                sent_at=dt_util.utcnow(),
                sent=len(devices),
                accepted=int(reply.get("accepted") or 0),
                cook_id=reply.get("cookId") if isinstance(reply.get("cookId"), str) else None,
                status=reply.get("status") if isinstance(reply.get("status"), str) else None,
                skipped=[s for s in skipped if isinstance(s, dict)][:12] if isinstance(skipped, list) else [],
            )
        finally:
            self._busy = False
        for update in list(self._listeners):
            update()
