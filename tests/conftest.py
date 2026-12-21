"""Fixtures for the Braai integration tests."""

from __future__ import annotations

import copy
from typing import Any

import pytest
from homeassistant.const import CONF_API_KEY
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.braai.const import API_BASE, DOMAIN

KEY = "test-key-abcdefghijklmnopqrstuvwxyz0123456789"
STATE_URL = f"{API_BASE}/home-assistant"
INGEST_URL = f"{API_BASE}/grill-box-ingest"

STATE: dict[str, Any] = {
    "version": 1,
    "key": {"tokenId": "tok-ha", "label": "Home Assistant"},
    "phase": "cooking",
    "cook": {
        "id": "cook-1",
        "title": "Brisket",
        "status": "active",
        "phase": "cooking",
        "url": "https://braai.ai/cook/cook-1",
        "grillType": "offset",
        "serveTime": "2026-12-21T22:00:00Z",
        "startedAt": "2026-12-21T06:00:00Z",
        "targetTempF": 203,
        "minutesBehind": 15,
        "running": "late",
        "stepsDone": 3,
        "stepsTotal": 12,
        "nextStep": {"title": "Wrap in butcher paper", "at": "2026-12-21T19:00:00Z"},
        "temperatures": {
            "meat": {"temperatureF": 165.2, "loggedAt": "2026-12-21T17:59:00Z"},
            "pit": {"temperatureF": 250, "loggedAt": "2026-12-21T17:59:30Z"},
        },
    },
    "live": {
        "status": "live_readings",
        "boxes": [
            {
                "tokenId": "tok-box",
                "label": "Backyard box",
                "connection": "connected",
                "lastSeenAt": "2026-12-21T17:59:50Z",
                "firmwareVersion": "2.1.1",
                "gauge": {
                    "temperatureF": 251,
                    "battery": 80,
                    "connection": "connected",
                    "lastSeenAt": "2026-12-21T17:59:50Z",
                },
                "probes": [
                    {
                        "id": "EC:E3:34:AA:9E:66",
                        "address": "EC:E3:34:AA:9E:66",
                        "tipF": 164.8,
                        "ambientF": 240,
                        "ring1F": None,
                        "ring2F": None,
                        "battery": 90,
                        "connection": "connected",
                        "lastSeenAt": "2026-12-21T17:59:50Z",
                        "brand": "Chef iQ",
                        "model": "CQ60",
                    }
                ],
            },
            {
                "tokenId": "tok-ha",
                "label": "Home Assistant",
                "connection": "connected",
                "lastSeenAt": "2026-12-21T17:59:50Z",
                "gauge": None,
                "probes": [],
            },
        ],
        "startPrompt": None,
    },
    "updatedAt": "2026-12-21T18:00:00Z",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/braai in every test."""
    yield


@pytest.fixture
def state() -> dict[str, Any]:
    return copy.deepcopy(STATE)


@pytest.fixture
def entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Braai (Home Assistant)",
        unique_id="tok-ha",
        data={CONF_API_KEY: KEY},
    )
