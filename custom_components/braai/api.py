"""A small client for the two Braai endpoints Home Assistant uses."""

from __future__ import annotations

from typing import Any

import aiohttp

from .const import API_BASE, INGEST_PATH, STATE_PATH

TIMEOUT = aiohttp.ClientTimeout(total=20)


class BraaiError(Exception):
    """Something went wrong talking to Braai."""


class BraaiAuthError(BraaiError):
    """The key was refused: wrong, removed, or never added."""


class BraaiRateLimitedError(BraaiError):
    """Braai asked us to slow down."""

    def __init__(self, retry_after: int) -> None:
        super().__init__(f"rate limited, retry after {retry_after}s")
        self.retry_after = retry_after


class BraaiClient:
    """Reads the account and sends temperatures with one grill box key."""

    def __init__(self, session: aiohttp.ClientSession, key: str, base_url: str = API_BASE) -> None:
        self._session = session
        self._key = key
        self._base = base_url.rstrip("/")

    @property
    def _headers(self) -> dict[str, str]:
        # No Origin header: Braai refuses browser calls to these endpoints.
        return {"Authorization": f"Bearer {self._key}", "Accept": "application/json"}

    async def async_get_state(self) -> dict[str, Any]:
        """The current cook, its temperatures, and every grill box's live readings."""
        data = await self._request("GET", STATE_PATH)
        if not isinstance(data, dict) or data.get("version") != 1:
            raise BraaiError("Braai sent an answer this version does not understand")
        return data

    async def async_send_readings(self, devices: list[dict[str, Any]]) -> dict[str, Any]:
        """Send temperatures the way a grill box does. Braai puts them on the running cook."""
        data = await self._request("POST", INGEST_PATH, json={"schemaVersion": 2, "devices": devices})
        return data if isinstance(data, dict) else {}

    async def _request(self, method: str, path: str, json: Any = None) -> Any:
        try:
            async with self._session.request(
                method,
                f"{self._base}{path}",
                headers=self._headers,
                json=json,
                timeout=TIMEOUT,
            ) as response:
                if response.status == 401:
                    raise BraaiAuthError("Braai did not accept the key")
                if response.status == 429:
                    try:
                        retry = int(response.headers.get("Retry-After", "30"))
                    except ValueError:
                        retry = 30
                    raise BraaiRateLimitedError(max(1, retry))
                if response.status >= 400:
                    raise BraaiError(f"Braai answered {response.status}")
                return await response.json(content_type=None)
        except BraaiError:
            raise
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise BraaiError(f"Could not reach Braai: {err}") from err
