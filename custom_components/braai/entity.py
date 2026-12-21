"""Shared entity bits."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import APP_URL, DOMAIN
from .coordinator import BraaiCoordinator


def account_device(coordinator: BraaiCoordinator) -> DeviceInfo:
    entry = coordinator.config_entry
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name="Braai",
        manufacturer="Braai",
        model="Cook",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=APP_URL,
    )


def box_device(coordinator: BraaiCoordinator, box: dict[str, Any]) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, f"box_{box['tokenId']}")},
        name=str(box.get("label") or "Grill box"),
        manufacturer="Braai",
        model="Grill box",
        sw_version=box.get("firmwareVersion") or None,
        via_device=(DOMAIN, coordinator.config_entry.entry_id),
    )


class BraaiEntity(CoordinatorEntity[BraaiCoordinator]):
    """An entity on the Braai account device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: BraaiCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = account_device(coordinator)

    @property
    def cook(self) -> dict[str, Any] | None:
        cook = (self.coordinator.data or {}).get("cook")
        return cook if isinstance(cook, dict) else None


def other_boxes(data: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Grill boxes on the account, leaving out this Home Assistant's own key."""
    if not data:
        return []
    own = (data.get("key") or {}).get("tokenId")
    boxes = (data.get("live") or {}).get("boxes") or []
    return [b for b in boxes if isinstance(b, dict) and b.get("tokenId") and b.get("tokenId") != own]


def find_box(data: dict[str, Any] | None, token_id: str) -> dict[str, Any] | None:
    return next((b for b in other_boxes(data) if b.get("tokenId") == token_id), None)
