"""Constants for the Braai integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "braai"

API_BASE: Final = "https://api.braai.ai/functions/v1"
STATE_PATH: Final = "/home-assistant"
INGEST_PATH: Final = "/grill-box-ingest"

APP_URL: Final = "https://braai.ai"
KEY_SETTINGS_URL: Final = "https://braai.ai/gear/thermometers?setup=home-assistant"

CONF_MEAT_SENSORS: Final = "meat_sensors"
CONF_PIT_SENSOR: Final = "pit_sensor"

POLL_INTERVAL: Final = timedelta(seconds=30)
# A grill box posts every 15 seconds. Braai keeps one reading per spot every 45.
FORWARD_INTERVAL: Final = timedelta(seconds=15)
# A sensor that has not reported for this long is not sent.
FORWARD_MAX_AGE: Final = timedelta(minutes=5)

# Braai's grill box ingest takes at most 8 probes and 12 devices per post.
MAX_MEAT_SENSORS: Final = 8

PHASES: Final = ["idle", "planned", "cooking", "resting"]

# Braai's own temperature locations on a cook.
LOCATIONS: Final = (
    "meat",
    "meat_1",
    "meat_2",
    "ambient",
    "ambient_1",
    "ambient_2",
    "ambient_3",
    "pit",
)
