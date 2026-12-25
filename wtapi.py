"""Spectra WTApi integration for wt-platoon.

Provides a thin client over https://wtapi.dev (see /docs for the OpenAPI spec).
All endpoints require an API key sent as `Authorization: Bearer <key>`.

Usage:
    from wtapi import WTApiClient
    client = WTApiClient(api_key="...")
    clan = client.get_clan(tag="[TAG]")
"""

from __future__ import annotations

import json
from typing import Any

import requests

API_BASE = "https://wtapi.dev"
RENDER_BASE = "https://render.wtapi.dev"

DEFAULT_TIMEOUT = 30


class WTApiError(Exception):
    """Raised when the WTApi returns an error response."""

    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


class WTApiClient:
    """Minimal client for the Spectra WTApi."""

    def __init__(self, api_key: str, base_url: str = API_BASE,
                 render_url: str = RENDER_BASE, timeout: int = DEFAULT_TIMEOUT):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.render_url = render_url.rstrip("/")
        self.timeout = timeout

    def _headers(self, extra: dict | None = None) -> dict:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "User-Agent": "wt-platoon/wtapi",
        }
        if extra:
            headers.update(extra)
        return headers

    def _post(self, path: str, headers: dict | None = None,
              json_body: Any = None, base: str | None = None) -> dict:
        url = f"{base or self.base_url}{path}"
        try:
            resp = requests.post(
                url,
                headers=self._headers(headers),
                json=json_body,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise WTApiError(f"Network error: {exc}") from exc
        if resp.status_code != 200:
            try:
                detail = resp.json().get("error", resp.text)
            except ValueError:
                detail = resp.text
            raise WTApiError(f"HTTP {resp.status_code}: {detail}", resp.status_code)
        return resp.json()

    # -- Game utils ---------------------------------------------------------

    def get_clan(self, tag: str | None = None, name: str | None = None,
                 clan_id: str | None = None) -> dict:
        """Get full squadron data. One of tag/name/id is required."""
        headers = {}
        if clan_id:
            headers["id"] = clan_id
        elif name:
            headers["name"] = name
        elif tag:
            headers["tag"] = tag
        else:
            raise ValueError("One of tag, name or clan_id is required")
        return self._post("/v1/game/clan", headers=headers)

    def get_profile(self, uid: str) -> dict:
        """Get public player profile by UID."""
        return self._post("/v1/game/profile", headers={"uid": str(uid)})

    def get_online(self, uids: list[str]) -> dict:
        """Check online status for a batch of UIDs (max 10 per call)."""
        if not uids:
            return {}
        if len(uids) > 10:
            raise ValueError("Maximum 10 UIDs per request")
        return self._post("/v1/game/online", json_body=[str(u) for u in uids])

    def search_users(self, nick_prefix: str) -> dict:
        """Find users by nick prefix."""
        return self._post("/v1/game/search", headers={"nick": nick_prefix})

    def get_leaderboard(self) -> dict:
        """Get the squadrons leaderboard."""
        return self._post("/v1/game/leaderboard")

    def get_squad_queue(self, tag: str) -> dict:
        """Get squadron battle squads (SQB queue)."""
        return self._post("/v1/game/queue", headers={"tag": tag})

    def get_release(self) -> dict:
        """Get the current War Thunder release info."""
        resp = requests.get(f"{self.base_url}/v1/game-data/release",
                            headers=self._headers(), timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    # -- Render utils -------------------------------------------------------

    def render_heatmap(self, config: dict) -> bytes:
        """Render a battle heatmap. Returns WebP bytes.

        config keys: decimal_id, map_type, resize_to, path_width, ...
        See https://wtapi.dev/docs for the full list.
        """
        url = f"{self.render_url}/v1/render/heatmap"
        try:
            resp = requests.post(
                url,
                headers=self._headers({"Accept": "image/webp"}),
                json=config,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise WTApiError(f"Network error: {exc}") from exc
        if resp.status_code != 200:
            raise WTApiError(f"HTTP {resp.status_code}: {resp.text}", resp.status_code)
        return resp.content

    # -- Replays ------------------------------------------------------------

    def search_replays(self, filters: dict) -> requests.Response:
        """Search replays. Returns the raw response (msgpack/zstd encoded)."""
        url = f"{self.base_url}/v1/replays/sort"
        resp = requests.post(
            url,
            headers=self._headers({"Content-Type": "application/json",
                                   "Accept": "application/msgpack"}),
            json=filters,
            timeout=self.timeout,
        )
        if resp.status_code not in (200, 404):
            raise WTApiError(f"HTTP {resp.status_code}: {resp.text}", resp.status_code)
        return resp

    def replay_ws_url(self, mode: str = "sqb") -> str:
        """WebSocket URL for live replays (sqb, tss, random)."""
        if mode not in ("sqb", "tss", "random"):
            raise ValueError("mode must be sqb, tss or random")
        return f"wss://wtapi.dev/v1/replays/ws/{mode}"
