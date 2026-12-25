"""Optional client for the public WTVector website data.

WTVector is an unofficial third-party service. No account or API key is
required for the read-only endpoints used here. Responses are cached in
memory for a short period to avoid repeated requests while the app is open.
"""

from __future__ import annotations

import datetime as dt
import threading
import time
from typing import Any

import requests

BASE_URL = "https://wtv.spectra.select/wtvector-api"
DEFAULT_TIMEOUT = 30
CACHE_TTL = 300


class WTVectorError(Exception):
    """Raised when WTVector cannot provide a usable response."""


def normalize_tag(value: Any) -> str:
    """Normalize a War Thunder tag for comparison with WTVector clan names."""
    text = str(value or "").strip().casefold()
    return text.strip("[]=").strip()


def find_clan(clans: list[dict], tag: str) -> dict | None:
    """Find a clan by tag, accepting the usual bracketed notation."""
    wanted = normalize_tag(tag)
    if not wanted:
        return None
    for clan in clans:
        if isinstance(clan, dict) and normalize_tag(clan.get("clan")) == wanted:
            return clan
    return None


def _integer(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def summarize_clan(clan: dict) -> dict:
    """Keep only the public fields used by Platoon."""
    return {
        "id": str(clan.get("id", "")),
        "tag": str(clan.get("clan", "")),
        "battles": _integer(clan.get("battles")),
        "wins": _integer(clan.get("wins")),
        "win_rate": _number(clan.get("winRate")),
        "rating": _integer(clan.get("rating")),
        "ceiling": _number(clan.get("ceiling")),
        "players": _integer(clan.get("players")),
    }


def _datetime(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def parse_schedule(payload: dict, fetched_at: str | None = None) -> dict:
    """Convert WTVector's timestamped schedule to Platoon's schedule shape."""
    try:
        source_weeks = payload["weeks"]
        if not source_weeks:
            raise ValueError("empty schedule")
        weeks = []
        for index, week in enumerate(source_weeks):
            starts = _datetime(week["startsAt"])
            ends = _datetime(week["endsAt"])
            source_week = _integer(week.get("week"), index)
            weeks.append({
                "num": source_week + 1,
                "source_week": source_week,
                "br": _number(week.get("br")),
                "start": starts.date(),
                "end": ends.date(),
                "tail": False,
                "starts_at": starts.isoformat(),
                "ends_at": ends.isoformat(),
            })
        weeks.sort(key=lambda week: (week["start"], week["num"]))
        season = str(payload.get("season") or "Squadron Battles")
        current_week = payload.get("currentWeek")
        if current_week is not None:
            current_week = _integer(current_week, -1) + 1
        sessions = payload.get("sessions")
        if sessions is None:
            sessions = []
        if not isinstance(sessions, list):
            raise ValueError("invalid sessions")
        sessions = [session for session in sessions if isinstance(session, dict)]
        return {
            "title": f"Squadron Battles ({season})",
            "source_url": "https://wtv.spectra.select/",
            "season_start": weeks[0]["start"],
            "season_end": weeks[-1]["end"],
            "weeks": weeks,
            "fetched_at": fetched_at or dt.datetime.now(dt.timezone.utc).isoformat(
                timespec="seconds"),
            "source": "wtvector",
            "forum_failed": False,
            "current_week": current_week,
            "sessions": sessions,
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise WTVectorError(f"Invalid WTVector schedule: {exc}") from None


def record_boards(payload: dict, limit: int = 5) -> list[dict]:
    """Return a small, display-ready selection of public record boards."""
    boards = payload.get("boards") if isinstance(payload, dict) else None
    if not isinstance(boards, dict):
        raise WTVectorError("Invalid WTVector records response")
    wanted = ("rating", "winRate", "kd", "sr")
    result = []
    for key in wanted:
        rows = boards.get(key) or []
        if not isinstance(rows, list):
            continue
        entries = []
        for row in rows[:limit]:
            if not isinstance(row, dict):
                continue
            entries.append({
                "id": str(row.get("id", "")),
                "name": str(row.get("name", "")),
                "battles": _integer(row.get("battles")),
                "value": _number(row.get("value")),
            })
        if entries:
            result.append({"key": key, "entries": entries})
    return result


class WTVectorClient:
    """Small read-only client with a short-lived in-memory cache."""

    def __init__(self, base_url: str = BASE_URL, timeout: int = DEFAULT_TIMEOUT,
                 cache_ttl: float = CACHE_TTL):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.cache_ttl = cache_ttl
        self._cache: dict[tuple, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get_json(self, path: str, params: dict | None = None) -> Any:
        params = params or {}
        key = (path, tuple(sorted(params.items())))
        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(key)
            if cached and now - cached[0] < self.cache_ttl:
                return cached[1]
        try:
            response = requests.get(
                f"{self.base_url}/{path}",
                params=params,
                headers={"Accept": "application/json",
                         "User-Agent": "wt-platoon-wtvector/+https://github.com/pixtolero/wt-platoon"},
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise WTVectorError(f"Could not reach WTVector: {exc}") from exc
        if response.status_code == 202:
            raise WTVectorError("WTVector is still calculating this data")
        if response.status_code != 200:
            raise WTVectorError(f"WTVector returned HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError:
            raise WTVectorError("WTVector returned invalid JSON") from None
        with self._lock:
            self._cache[key] = (time.monotonic(), payload)
        return payload

    def get_squadron(self, tag: str, season: str = "") -> dict:
        payload = self.get_json("data", {"season": season, "section": "clans"})
        if not isinstance(payload, dict):
            raise WTVectorError("Invalid WTVector squadron response")
        clans = payload.get("clans") or []
        if not isinstance(clans, list):
            raise WTVectorError("Invalid WTVector clan leaderboard")
        clan = find_clan(clans, tag)
        if clan is None:
            raise WTVectorError("Squadron not found on WTVector")
        summary = summarize_clan(clan)
        summary["rank"] = next(
            (index + 1 for index, item in enumerate(clans) if item is clan), None)
        summary["clans_count"] = len(clans)
        return summary

    def get_clan_leaderboard(self, season: str = "", limit: int = 10) -> list[dict]:
        payload = self.get_json("data", {"season": season, "section": "clans"})
        if not isinstance(payload, dict) or not isinstance(payload.get("clans"), list):
            raise WTVectorError("Invalid WTVector clan leaderboard")
        result = []
        for index, clan in enumerate(payload["clans"][:limit], 1):
            if not isinstance(clan, dict):
                continue
            summary = summarize_clan(clan)
            summary["rank"] = index
            result.append(summary)
        return result

    def get_schedule(self, season: str = "") -> dict:
        return self.get_json("meta/schedule", {"season": season})

    def get_records(self, season: str = "", kind: str = "players") -> dict:
        return self.get_json("records", {
            "season": season, "kind": kind, "minimum": 0, "mode": "absolute",
        })
