"""Braai binary sensors: cooking, running late, a cook waiting to start, and box connectivity."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import BraaiConfigEntry
from .coordinator import BraaiCoordinator
from .entity import BraaiEntity, box_device, find_box, other_boxes


@dataclass(frozen=True, kw_only=True)
class BraaiBinaryDescription(BinarySensorEntityDescription):
    value: Callable[[dict[str, Any]], bool]
    attrs: Callable[[dict[str, Any]], dict[str, Any] | None] = lambda data: None


def _prompt(data: dict[str, Any]) -> dict[str, Any]:
    return (data.get("live") or {}).get("startPrompt") or {}


BINARY_SENSORS: tuple[BraaiBinaryDescription, ...] = (
    BraaiBinaryDescription(
        key="cooking",
        device_class=BinarySensorDeviceClass.RUNNING,
        value=lambda data: data.get("phase") in ("cooking", "resting"),
    ),
    BraaiBinaryDescription(
        key="running_late",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value=lambda data: ((data.get("cook") or {}).get("running")) == "late",
    ),
    BraaiBinaryDescription(
        key="start_prompt",
        value=lambda data: bool(_prompt(data).get("cooks")),
        attrs=lambda data: {"cooks": _prompt(data).get("cooks") or []},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BraaiConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(BraaiBinarySensor(coordinator, d) for d in BINARY_SENSORS)

    known: set[str] = set()

    @callback
    def add_boxes() -> None:
        new = []
        for box in other_boxes(coordinator.data):
            if box["tokenId"] not in known:
                known.add(box["tokenId"])
                new.append(BoxOnlineSensor(coordinator, box))
        if new:
            async_add_entities(new)

    add_boxes()
    entry.async_on_unload(coordinator.async_add_listener(add_boxes))


class BraaiBinarySensor(BraaiEntity, BinarySensorEntity):
    entity_description: BraaiBinaryDescription

    def __init__(self, coordinator: BraaiCoordinator, description: BraaiBinaryDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        return self.entity_description.value(self.coordinator.data or {})

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self.entity_description.attrs(self.coordinator.data or {})


class BoxOnlineSensor(CoordinatorEntity[BraaiCoordinator], BinarySensorEntity):
    """On when the grill box posted to Braai in the last two minutes."""

    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "box_online"

    def __init__(self, coordinator: BraaiCoordinator, box: dict[str, Any]) -> None:
        super().__init__(coordinator)
        self._token_id = str(box["tokenId"])
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{self._token_id}_online"
        self._attr_device_info = box_device(coordinator, box)

    @property
    def is_on(self) -> bool:
        box = find_box(self.coordinator.data, self._token_id)
        return bool(box and box.get("connection") == "connected")

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        box = find_box(self.coordinator.data, self._token_id)
        if not box:
            return None
        return {"last_seen_at": box.get("lastSeenAt"), "firmware": box.get("firmwareVersion")}
