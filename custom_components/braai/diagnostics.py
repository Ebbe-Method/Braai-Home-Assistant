"""Diagnostics with the key left out."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant

from . import BraaiConfigEntry

TO_REDACT = {CONF_API_KEY, "address", "probeAddress", "url"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: BraaiConfigEntry) -> dict[str, Any]:
    data = entry.runtime_data
    result = data.forwarder.result
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "state": async_redact_data(data.coordinator.data or {}, TO_REDACT),
        "forwarder": {
            "enabled": data.forwarder.enabled,
            "sent_at": result.sent_at.isoformat() if result.sent_at else None,
            "sent": result.sent,
            "accepted": result.accepted,
            "status": result.status,
            "error": result.error,
        },
    }
