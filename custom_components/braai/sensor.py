"""Braai sensors: the cook, its temperatures, and every grill box probe."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import BraaiConfigEntry
from .const import PHASES
from .coordinator import BraaiCoordinator
from .entity import BraaiEntity, box_device, find_box, other_boxes
from .forwarder import BraaiForwarder

Cook = dict[str, Any]


def _time(value: Any) -> datetime | None:
    return dt_util.parse_datetime(value) if isinstance(value, str) else None


def _reading(cook: Cook | None, location: str) -> dict[str, Any] | None:
    temps = (cook or {}).get("temperatures") or {}
    reading = temps.get(location)
    return reading if isinstance(reading, dict) else None


def _progress(cook: Cook | None) -> float | None:
    if not cook or not cook.get("stepsTotal"):
        return None
    return round(100 * cook.get("stepsDone", 0) / cook["stepsTotal"])


@dataclass(frozen=True, kw_only=True)
class BraaiSensorDescription(SensorEntityDescription):
    """A cook sensor and how to read it from Braai's answer."""

    value: Callable[[dict[str, Any], Cook | None], Any]
    attrs: Callable[[dict[str, Any], Cook | None], dict[str, Any] | None] = lambda data, cook: None
    needs_cook: bool = True


def _temperature(key: str, location: str) -> BraaiSensorDescription:
    return BraaiSensorDescription(
        key=key,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        suggested_display_precision=0,
        value=lambda data, cook: (_reading(cook, location) or {}).get("temperatureF"),
        attrs=lambda data, cook: {"logged_at": (_reading(cook, location) or {}).get("loggedAt")},
    )


SENSORS: tuple[BraaiSensorDescription, ...] = (
    BraaiSensorDescription(
        key="cook",
        value=lambda data, cook: (cook or {}).get("title"),
        attrs=lambda data, cook: {
            "cook_id": (cook or {}).get("id"),
            "status": (cook or {}).get("status"),
            "url": (cook or {}).get("url"),
            "grill_type": (cook or {}).get("grillType"),
        },
        needs_cook=False,
    ),
    BraaiSensorDescription(
        key="phase",
        device_class=SensorDeviceClass.ENUM,
        options=PHASES,
        value=lambda data, cook: data.get("phase") if data.get("phase") in PHASES else None,
        needs_cook=False,
    ),
    BraaiSensorDescription(
        key="serve_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda data, cook: _time((cook or {}).get("serveTime")),
    ),
    BraaiSensorDescription(
        key="started",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda data, cook: _time((cook or {}).get("startedAt")),
    ),
    BraaiSensorDescription(
        key="next_step",
        value=lambda data, cook: ((cook or {}).get("nextStep") or {}).get("title"),
        attrs=lambda data, cook: {"at": ((cook or {}).get("nextStep") or {}).get("at")},
    ),
    BraaiSensorDescription(
        key="next_step_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda data, cook: _time(((cook or {}).get("nextStep") or {}).get("at")),
    ),
    BraaiSensorDescription(
        key="minutes_behind",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value=lambda data, cook: (cook or {}).get("minutesBehind") if (cook or {}).get("status") == "active" else None,
    ),
    BraaiSensorDescription(
        key="progress",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda data, cook: _progress(cook),
        attrs=lambda data, cook: {
            "steps_done": (cook or {}).get("stepsDone"),
            "steps_total": (cook or {}).get("stepsTotal"),
        },
    ),
    BraaiSensorDescription(
        key="target_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        suggested_display_precision=0,
        value=lambda data, cook: (cook or {}).get("targetTempF"),
    ),
    _temperature("meat_temperature", "meat"),
    _temperature("meat_2_temperature", "meat_1"),
    _temperature("meat_3_temperature", "meat_2"),
    _temperature("ambient_temperature", "ambient"),
    _temperature("ambient_2_temperature", "ambient_1"),
    _temperature("ambient_3_temperature", "ambient_2"),
    _temperature("ambient_4_temperature", "ambient_3"),
    _temperature("pit_temperature", "pit"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BraaiConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    entities: list[SensorEntity] = [BraaiCookSensor(coordinator, d) for d in SENSORS]
    if entry.runtime_data.forwarder.enabled:
        entities.append(BraaiForwardSensor(coordinator, entry.runtime_data.forwarder))
    async_add_entities(entities)

    # Grill boxes and their probes come and go, so add new ones as they show up.
    known: set[str] = set()

    @callback
    def add_box_entities() -> None:
        new: list[SensorEntity] = []
        for box in other_boxes(coordinator.data):
            token_id = box["tokenId"]
            if box.get("gauge") is not None and f"{token_id}:gauge" not in known:
                known.add(f"{token_id}:gauge")
                new.append(BoxGaugeSensor(coordinator, box))
            for probe in box.get("probes") or []:
                key = f"{token_id}:{probe.get('id')}"
                if probe.get("id") and key not in known:
                    known.add(key)
                    new.append(BoxProbeSensor(coordinator, box, probe))
        if new:
            async_add_entities(new)

    add_box_entities()
    entry.async_on_unload(coordinator.async_add_listener(add_box_entities))


class BraaiCookSensor(BraaiEntity, SensorEntity):
    """One fact about the current cook."""

    entity_description: BraaiSensorDescription

    def __init__(self, coordinator: BraaiCoordinator, description: BraaiSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.coordinator.data or {}, self.cook)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.needs_cook and self.cook is None:
            return None
        return self.entity_description.attrs(self.coordinator.data or {}, self.cook)


class BraaiForwardSensor(BraaiEntity, SensorEntity):
    """When Home Assistant last sent temperatures to Braai, and what Braai did with them."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: BraaiCoordinator, forwarder: BraaiForwarder) -> None:
        super().__init__(coordinator, "last_sent")
        self._forwarder = forwarder

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._forwarder.async_add_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        # Sending does not depend on the poll, so this stays up when a poll fails.
        return True

    @property
    def native_value(self) -> datetime | None:
        return self._forwarder.result.sent_at

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        result = self._forwarder.result
        return {
            "sensors_sent": result.sent,
            "readings_accepted": result.accepted,
            "cook_id": result.cook_id,
            "status": result.status,
            "error": result.error,
            "skipped": result.skipped,
        }


class _BoxEntity(CoordinatorEntity[BraaiCoordinator]):
    """An entity on one grill box device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: BraaiCoordinator, box: dict[str, Any]) -> None:
        super().__init__(coordinator)
        self._token_id = str(box["tokenId"])
        self._attr_device_info = box_device(coordinator, box)

    @property
    def box(self) -> dict[str, Any] | None:
        return find_box(self.coordinator.data, self._token_id)


class BoxGaugeSensor(_BoxEntity, SensorEntity):
    """The grill gauge on a grill box."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.FAHRENHEIT
    _attr_suggested_display_precision = 0
    _attr_translation_key = "box_gauge"

    def __init__(self, coordinator: BraaiCoordinator, box: dict[str, Any]) -> None:
        super().__init__(coordinator, box)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{self._token_id}_gauge"

    @property
    def _gauge(self) -> dict[str, Any] | None:
        gauge = (self.box or {}).get("gauge")
        return gauge if isinstance(gauge, dict) else None

    @property
    def available(self) -> bool:
        return super().available and self._gauge is not None and self._gauge.get("connection") != "offline"

    @property
    def native_value(self) -> float | None:
        return (self._gauge or {}).get("temperatureF")

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        gauge = self._gauge
        if gauge is None:
            return None
        return {key: gauge.get(key) for key in ("battery", "connection", "lastSeenAt", "brand", "model")}


class BoxProbeSensor(_BoxEntity, SensorEntity):
    """One probe's tip temperature, as a grill box last heard it."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.FAHRENHEIT
    _attr_suggested_display_precision = 0
    _attr_translation_key = "box_probe"

    def __init__(self, coordinator: BraaiCoordinator, box: dict[str, Any], probe: dict[str, Any]) -> None:
        super().__init__(coordinator, box)
        self._probe_id = str(probe["id"])
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{self._token_id}_{self._probe_id}"
        label = " ".join(str(part) for part in (probe.get("brand"), probe.get("model")) if part)
        self._attr_translation_placeholders = {"probe": label or self._probe_id}

    @property
    def _probe(self) -> dict[str, Any] | None:
        for probe in (self.box or {}).get("probes") or []:
            if str(probe.get("id")) == self._probe_id:
                return probe
        return None

    @property
    def available(self) -> bool:
        return super().available and self._probe is not None and self._probe.get("connection") != "offline"

    @property
    def native_value(self) -> float | None:
        return (self._probe or {}).get("tipF")

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        probe = self._probe
        if probe is None:
            return None
        attrs = {
            "ambient_f": probe.get("ambientF"),
            "ring1_f": probe.get("ring1F"),
            "ring2_f": probe.get("ring2F"),
            "battery": probe.get("battery"),
            "address": probe.get("address"),
            "connection": probe.get("connection"),
            "last_seen_at": probe.get("lastSeenAt"),
        }
        return {key: value for key, value in attrs.items() if value is not None}
