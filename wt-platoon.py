#!/usr/bin/env python3
# WT-Platoon — War Thunder squadron manager
# Copyright (c) 2026 pixtolero
# SPDX-License-Identifier: MIT
#
# Fetches public squadron data from warthunder.com, shows members,
# filters/sorts them, and exports to CSV. Also fetches the current
# Squadron Battles season schedule from forum.warthunder.com, or from
# data/season.json on GitHub when the forum cannot provide it.
#
# Dependencies (Arch/CachyOS):
#   sudo pacman -S python-gobject gtk4 libadwaita python-requests python-beautifulsoup4
# Run:  python wt-platoon.py

# Single source of truth for the version (read by scripts/release.py and install.sh).
__version__ = "1.6.2"

import sys

if __name__ == "__main__" and "--version" in sys.argv[1:]:
    print(f"wt-platoon {__version__}")
    sys.exit(0)

import csv
import datetime as dt
import json
import os
import re
import shutil
import sqlite3
import threading
import xml.etree.ElementTree as ET
from contextlib import closing
from urllib.parse import quote
from pathlib import Path

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent))
from translations import LANGUAGES, N_, month_names, set_language, tr  # noqa: E402
from tray import Tray  # noqa: E402
from wtvector import (WTVectorClient, parse_schedule as parse_wtvector_schedule,
                      record_boards as wtvector_record_boards)  # noqa: E402

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib, Gio, Gdk, Pango  # noqa: E402

APP_ID = "io.github.pixtolero.WTPlatoon"
APP_NAME = "WT-Platoon"
IN_FLATPAK = Path("/.flatpak-info").exists()


def user_dir(variable: str, default: str, flatpak: bool = IN_FLATPAK) -> Path:
    """Base folder for the app files. The Flatpak sandbox only keeps what is
    under the XDG variables; elsewhere the historical path is unchanged."""
    return Path((flatpak and os.environ.get(variable)) or Path.home() / default)


CONFIG_DIR = user_dir("XDG_CONFIG_HOME", ".config") / "wt-platoon"
CONFIG_FILE = CONFIG_DIR / "config.json"
CACHE_DIR = user_dir("XDG_CACHE_HOME", ".cache") / "wt-platoon"
DEBUG_HTML = CACHE_DIR / "last_fetch.html"
SQUADRON_CACHE = CACHE_DIR / "squadron.json"
REFRESH_COOLDOWN = 300  # seconds: no new request while the data is this recent
HISTORY_DB = user_dir("XDG_DATA_HOME", ".local/share") / "wt-platoon" / "history.db"
DATA_HOME = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
NOTES_DB = DATA_HOME / "wt-platoon" / "notes.db"
LEGACY_NOTES_DB = DATA_HOME / "notes.db"  # where 1.5.0 and 1.6.0 wrote them
AUTOSTART_FILE = (Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
                  / "autostart" / "io.github.pixtolero.WTPlatoon.desktop")
TRAY_ICON = "io.github.pixtolero.WTPlatoon-symbolic"
BACKGROUND_TICK = 600  # seconds between checks of the age of the data
REPO_URL = "https://github.com/pixtolero/wt-platoon"
LATEST_RELEASE_URL = "https://api.github.com/repos/pixtolero/wt-platoon/releases/latest"
UA = {
    "User-Agent": f"wt-platoon/{__version__} (+https://github.com/pixtolero/wt-platoon)",
    "Accept": "text/html,application/xhtml+xml,application/rss+xml,application/json",
    "Accept-Language": "en-US,en;q=0.9",
}

SEASON_FEED_URL = (
    "https://forum.warthunder.com/t/"
    "season-schedule-for-squadron-battles-01-11-31-12-2026/4446.rss"
)
SEASON_FEED_SEARCH = (
    'https://forum.warthunder.com/search.json?q='
    'title%3A%22Season%20Schedule%20for%20Squadron%20Battles%22%20order%3Alatest'
)

# season dates edited by hand, used when the forum cannot provide them
SEASON_FILE_URL = (
    "https://raw.githubusercontent.com/pixtolero/wt-platoon/main/data/season.json"
)

DATE_RE = re.compile(r"\d{2}\.\d{2}\.\d{4}")
RANKS = ["Commander", "Deputy", "Officer", "Sergeant", "Private"]
# raw role keys of the site that are not the English name of the rank
RANK_KEYS = {"regular": "Private"}


def rank_label(rank: str) -> str:
    """Translated rank name (unknown ranks are shown as the site gives them)."""
    return tr(rank)


JUNK_LINE_RE = re.compile(
    r"(?i)(squadron rating|personal clan|date of entry|clan stat|leaderboard"
    r"|number of players|\(rb\)|^n/a$)"
)
DESCRIPTION_END_RE = re.compile(
    r"(?i)(date of creation|clan stat|squadron rating|personal clan)"
)
ACTIVITY_MAX = 3960  # maximum activity in the game

def fmt_day(date: dt.date) -> str:
    """e.g. '03 December 2026'. Months come from our own tables, not the system
    locale (strftime would follow LC_TIME instead of the chosen language)."""
    return f"{date.day:02d} {month_names()[date.month - 1]} {date.year}"


def fmt_day_abbr(date: dt.date) -> str:
    """e.g. '03 Dec 2026'."""
    return f"{date.day:02d} {month_names(True)[date.month - 1]} {date.year}"


def fmt_day_month_abbr(date: dt.date) -> str:
    """e.g. '03 Dec' (no year)."""
    return f"{date.day:02d} {month_names(True)[date.month - 1]}"


# "1 week мах BR 14.7 (01.11 — 08.11)" — note: 'мах' is Cyrillic on the forum
WEEK_RE = re.compile(
    r"(\d+)\s*week\s*(?:мах|max)\s*BR\s*([0-9]+(?:\.[0-9]+)?)"
    r"\s*\((\d{2}\.\d{2})\s*[—–-]\s*(\d{2}\.\d{2})\)",
    re.IGNORECASE,
)
# "Until the end of season, мах BR 4.7 (28.12 — 31.12)"
TAIL_WEEK_RE = re.compile(
    r"[еe]nd of season,?\s*(?:мах|max)\s*BR\s*([0-9]+(?:\.[0-9]+)?)"
    r"\s*\((\d{2}\.\d{2})\s*[—–-]\s*(\d{2}\.\d{2})\)",
    re.IGNORECASE,
)
TITLE_DATES_RE = re.compile(
    r"\((\d{2}\.\d{2})\s*-\s*(\d{2}\.\d{2}\.\d{4})\)"
)

STYLE_CSS = """
.rank-badge { min-width: 13px; min-height: 13px; border-radius: 7px; }
.rank-Commander { background-color: #e5534b; }
.rank-Deputy    { background-color: #e08c2f; }
.rank-Officer   { background-color: #4a90d9; }
.rank-Sergeant  { background-color: #3ba55d; }
.rank-Private   { background-color: #9a9996; }
.levelbar.personal block { min-height: 7px; border-radius: 4px; }
.levelbar.season block { min-height: 12px; border-radius: 6px; }
.stat-card {
  border-radius: 12px;
  padding: 12px 18px;
  min-width: 130px;
}
.stat-value { font-size: 26px; font-weight: 800; }
.stat-caption { font-size: 12px; }
.description-card {
  border-radius: 12px;
  padding: 14px 18px;
}
.sre-current { background-color: alpha(#6d4aff, 0.12); }
.rank-legend-chip {
  border-radius: 999px;
  padding: 5px 12px 5px 8px;
}
.rank-legend-chip label { font-size: 12px; }
.chip-active {
  background-color: alpha(#6d4aff, 0.22);
}
"""


# --------------------------------------------------------------------------- #
# Cairo helpers                                                               #
# --------------------------------------------------------------------------- #

def rounded_rect_path(cr, x, y, w, h, r):
    """Rounded rectangle path, hand-built with arcs.

    Used instead of cr.rounded_rectangle(), which only exists in
    cairo >= 1.22 — older versions (as shipped on some distros) raise
    AttributeError *inside* the GTK draw callback, where the exception is
    swallowed and the drawing silently stops mid-way.
    """
    r = max(min(r, w / 2.0, h / 2.0), 0.0)
    if r <= 0.0 or h <= 0.0:
        cr.rectangle(x, y, max(w, 0.1), max(h, 0.1))
        return
    deg = 3.141592653589793 / 180.0
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -90 * deg, 0 * deg)          # top-right
    cr.arc(x + w - r, y + h - r, r, 0 * deg, 90 * deg)       # bottom-right
    cr.arc(x + r, y + h - r, r, 90 * deg, 180 * deg)         # bottom-left
    cr.arc(x + r, y + r, r, 180 * deg, 270 * deg)            # top-left
    cr.close_path()


# --------------------------------------------------------------------------- #
# Background mode: start at login, tray icon                                  #
# --------------------------------------------------------------------------- #

def launch_command(script: Path | None = None, data_home: Path | None = None) -> list[str]:
    """Command that starts this app: the package's wrapper when it names one, the
    installed launcher when the app was installed with install.sh, otherwise the
    interpreter and this script."""
    wrapper = os.environ.get("WT_PLATOON_LAUNCHER")  # set by package.nix
    if wrapper:
        # a profile link to the same wrapper survives upgrades, the store path not
        on_path = shutil.which("wt-platoon")
        if on_path and os.path.realpath(on_path) == os.path.realpath(wrapper):
            return [on_path]
        return [wrapper]
    script = (script or Path(__file__)).resolve()
    data_home = data_home or DATA_HOME
    installed = data_home / "wt-platoon" / "wt-platoon.py"
    launcher = Path.home() / ".local" / "bin" / "wt-platoon"
    if installed.exists() and installed.resolve() == script and launcher.exists():
        return [str(launcher)]
    return [sys.executable, str(script)]


def _desktop_arg(arg: str) -> str:
    """One argument of a .desktop Exec line (quoted, special characters escaped)."""
    arg = re.sub(r'(["`$\\])', r"\\\1", arg)
    return '"' + arg.replace("%", "%%") + '"'


def autostart_entry(command: list[str]) -> str:
    exec_line = " ".join(_desktop_arg(a) for a in [*command, "--background"])
    return ("[Desktop Entry]\nType=Application\nName=WT-Platoon\n"
            "Comment=War Thunder squadron manager\n"
            f"Exec={exec_line}\nIcon={APP_ID}\nTerminal=false\n"
            "X-GNOME-Autostart-enabled=true\n")


def set_autostart(enabled: bool, path: Path = AUTOSTART_FILE,
                  command: list[str] | None = None) -> None:
    """Create or remove the start-at-login entry (OSError on failure)."""
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(autostart_entry(command or launch_command()), encoding="utf-8")
    else:
        path.unlink(missing_ok=True)


def repair_autostart(cfg: dict, path: Path = AUTOSTART_FILE,
                     command: list[str] | None = None) -> None:
    """Write the start-at-login entry again when the setting is on and the file
    is gone (uninstall of another copy, cleanup). An existing file is left as it
    is, so that edits made to it are kept."""
    if not (cfg.get("autostart") and cfg.get("background")) or IN_FLATPAK:
        return
    try:
        if not path.exists():
            set_autostart(True, path, command)
    except OSError as exc:
        print(f"Could not restore the start at login entry: {exc}", file=sys.stderr)


def tray_icon_theme_path() -> str:
    """Folder that holds hicolor/symbolic/apps/<icon>.svg: the installed one,
    or the one next to this script when running from a checkout."""
    relative = Path("hicolor/symbolic/apps") / f"{TRAY_ICON}.svg"
    for base in (DATA_HOME / "icons", Path(__file__).resolve().parent / "data" / "icons"):
        if (base / relative).exists():
            return str(base)
    return ""


def due_for_fetch(data: dict | None, hours: float, now: dt.datetime) -> bool:
    """True when the squadron data is older than ``hours`` (or missing)."""
    if not data:
        return True
    try:
        age = now - dt.datetime.fromisoformat(data["fetched_at"])
    except (KeyError, ValueError):
        return True
    return age.total_seconds() >= hours * 3600


def retry_allowed(failures: int, last_failure: dt.datetime | None, hours: float,
                  now: dt.datetime) -> bool:
    """After failed fetches, wait longer each time (10, 20, 40 minutes...), up
    to the chosen fetch interval."""
    if not failures or last_failure is None:
        return True
    delay = min(BACKGROUND_TICK * 2 ** min(failures - 1, 16), hours * 3600)
    # a minute of slack, so that a timer tick is not missed by a few seconds
    return (now - last_failure).total_seconds() >= delay - 60


# --------------------------------------------------------------------------- #
# Update check                                                                #
# --------------------------------------------------------------------------- #

def newer_version(tag: str, current: str = __version__) -> str | None:
    """The version of a release tag ("v1.3.0") when it is newer than ``current``,
    else None."""
    latest = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", tag or "")
    ours = re.match(r"(\d+)\.(\d+)\.(\d+)(-)?", current)
    if not (latest and ours):
        return None
    # a release is newer than its own pre-releases (1.3.0 > 1.3.0-rc.1)
    new = (*map(int, latest.groups()), 1)
    old = (*map(int, ours.groups()[:3]), 0 if ours.group(4) else 1)
    return ".".join(latest.groups()) if new > old else None


def check_for_update() -> str | None:
    """Ask GitHub for the latest release. None when up to date or when it cannot
    be known (offline, rate limit): the check must never get in the way."""
    try:
        resp = requests.get(LATEST_RELEASE_URL, headers=UA, timeout=15)
        resp.raise_for_status()
        return newer_version(str(resp.json()["tag_name"]))
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None


# --------------------------------------------------------------------------- #
# Config                                                                      #
# --------------------------------------------------------------------------- #

def squadron_tags(cfg: dict) -> list[str]:
    tags = []
    seen = set()
    raw = cfg.get("squadron_tags", [])
    if not isinstance(raw, list):
        raw = []
    for value in [*raw, cfg.get("squadron_tag", "")]:
        if not isinstance(value, str):
            continue
        tag = value.strip()
        key = tag.casefold()
        if tag and key not in seen:
            tags.append(tag)
            seen.add(key)
    return tags


def set_squadron_tags(cfg: dict, tags: list[str], active: str | None = None) -> None:
    cleaned = []
    seen = set()
    for value in tags:
        if not isinstance(value, str):
            continue
        tag = value.strip()
        key = tag.casefold()
        if tag and key not in seen:
            cleaned.append(tag)
            seen.add(key)
    active_key = active.strip().casefold() if isinstance(active, str) else ""
    active = next((tag for tag in cleaned if tag.casefold() == active_key),
                  cleaned[0] if cleaned else "")
    cfg["squadron_tags"] = cleaned
    cfg["squadron_tag"] = active


def load_config() -> dict:
    defaults = {
        "squadron_tag": "", "squadron_tags": [], "min_rating": 500, "inactive_days": 3,
        "discord_webhook": "", "discord_names": False, "discord_weekly": False,
        "discord_daily": False,
        "sort_by": "activity", "sort_reverse": False, "language": "auto",
        "background": False, "autostart": False, "fetch_hours": 6,
        "check_updates": True,
        "wtvector_enabled": False,
    }
    try:
        saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        cfg = {**defaults, **saved}
    except Exception:
        cfg = defaults.copy()
    set_squadron_tags(cfg, squadron_tags(cfg), cfg.get("squadron_tag"))
    return cfg


def save_config(cfg: dict) -> None:
    try:
        cfg = dict(cfg)
        set_squadron_tags(cfg, squadron_tags(cfg), cfg.get("squadron_tag"))
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.touch(mode=0o600)
        CONFIG_FILE.chmod(0o600)
        CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# History (SQLite): one snapshot per squadron and per day                     #
# --------------------------------------------------------------------------- #

HISTORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY,
    tag TEXT NOT NULL,
    day TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    UNIQUE (tag, day)
);
CREATE TABLE IF NOT EXISTS member_stats (
    snapshot_id INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    rank TEXT NOT NULL,
    personal_rating INTEGER,
    activity INTEGER,
    joined TEXT NOT NULL,
    PRIMARY KEY (snapshot_id, name)
);
"""


NOTES_SCHEMA = """
CREATE TABLE IF NOT EXISTS member_notes (
    tag TEXT NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    note TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tag, name)
);
"""


def migrate_notes(old: Path = LEGACY_NOTES_DB, new: Path = NOTES_DB) -> None:
    """Move the notes of 1.5.0/1.6.0 into the app folder. A "notes.db" without
    our table belongs to something else and is left alone."""
    if new.exists() or not old.exists():
        return
    try:
        with closing(sqlite3.connect(old)) as db:
            ours = db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' "
                              "AND name = 'member_notes'").fetchone()
        if ours:
            new.parent.mkdir(parents=True, exist_ok=True)
            old.rename(new)
    except (OSError, sqlite3.Error) as exc:
        print(f"Could not move the recruitment notes: {exc}")


def load_notes(tag: str, path: Path = NOTES_DB) -> dict:
    path = Path(path)
    if not path.exists():
        return {}
    with closing(sqlite3.connect(path)) as db:
        db.executescript(NOTES_SCHEMA)
        rows = db.execute(
            "SELECT name, status, note, updated_at FROM member_notes WHERE tag = ?",
            (tag.lower(),),
        ).fetchall()
    return {name: {"status": status, "note": note, "updated_at": updated}
            for name, status, note, updated in rows}


def save_note(tag: str, name: str, status: str = "", note: str = "",
              path: Path = NOTES_DB) -> None:
    if not isinstance(tag, str) or not tag.strip() or not isinstance(name, str) or not name.strip():
        raise ValueError("Squadron and member are required.")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    updated = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    with closing(sqlite3.connect(path)) as db:
        db.executescript(NOTES_SCHEMA)
        with db:
            db.execute(
                "INSERT OR REPLACE INTO member_notes (tag, name, status, note, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (tag.lower(), name, status.strip(), note.strip(), updated),
            )


def _write_snapshot(db: sqlite3.Connection, data: dict) -> None:
    tag, day = data["tag"].lower(), data["fetched_at"][:10]
    db.execute("DELETE FROM snapshots WHERE tag = ? AND day = ?", (tag, day))
    snapshot_id = db.execute(
        "INSERT INTO snapshots (tag, day, fetched_at) VALUES (?, ?, ?)",
        (tag, day, data["fetched_at"]),
    ).lastrowid
    db.executemany(
        "INSERT OR REPLACE INTO member_stats VALUES (?, ?, ?, ?, ?, ?)",
        [(snapshot_id, m["name"], m["rank"], m["personal_rating"],
          m["activity"], m["joined"]) for m in data["members"]],
    )


def save_snapshot(data: dict, path: Path = HISTORY_DB) -> bool:
    """Store a fetched squadron, replacing an earlier one of the same day (UTC).

    Returns False without writing if members are missing from the list, as a
    partial page would later look like departures.
    """
    if not is_complete(data):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(HISTORY_SCHEMA)
        with db:  # one transaction
            _write_snapshot(db, data)
    return True


HISTORY_BACKUP_FORMAT = "wt-platoon-history"
HISTORY_BACKUP_VERSION = 1


def _backup_member(value: dict) -> dict:
    if not isinstance(value, dict):
        raise ValueError
    name, rank = value["name"], value["rank"]
    joined = value["joined"]
    rating, activity = value["personal_rating"], value["activity"]
    if (not isinstance(name, str) or not name.strip() or rank not in RANKS
            or not isinstance(joined, str) or not DATE_RE.fullmatch(joined)
            or any(v is not None and (not isinstance(v, int) or isinstance(v, bool))
                   for v in (rating, activity))):
        raise ValueError
    return {"name": name, "rank": rank, "personal_rating": rating,
            "activity": activity, "joined": joined}


def _backup_entries(payload: dict) -> list[dict]:
    if (not isinstance(payload, dict)
            or payload.get("format") != HISTORY_BACKUP_FORMAT
            or payload.get("version") != HISTORY_BACKUP_VERSION):
        raise ValueError
    snapshots = payload["snapshots"]
    if not isinstance(snapshots, list) or not snapshots:
        raise ValueError
    entries, seen = [], set()
    for item in snapshots:
        if not isinstance(item, dict):
            raise ValueError
        tag, day = item["tag"], item["day"]
        fetched, members, count = item["fetched_at"], item["members"], item["members_count"]
        if not isinstance(tag, str) or not tag.strip() or not isinstance(members, list):
            raise ValueError
        day = dt.date.fromisoformat(day).isoformat()
        dt.datetime.fromisoformat(fetched)
        if (fetched[:10] != day or not isinstance(count, int) or isinstance(count, bool)
                or count != len(members)):
            raise ValueError
        tag = tag.strip().lower()
        if (tag, day) in seen:
            raise ValueError
        entries.append({"tag": tag, "fetched_at": fetched, "members_count": count,
                        "members": [_backup_member(member) for member in members]})
        seen.add((tag, day))
    return entries


def export_history(destination: Path, path: Path = HISTORY_DB) -> Path:
    path, destination = Path(path), Path(destination)
    if path.resolve() == destination.resolve():
        raise ValueError(tr("Refusing to overwrite the history database."))
    if not path.exists():
        raise ValueError(tr("No history to export."))
    snapshots = []
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute(
            "SELECT id, tag, day, fetched_at FROM snapshots ORDER BY tag, day"
        ).fetchall()
        for snapshot_id, tag, day, fetched_at in rows:
            members = db.execute(
                "SELECT name, rank, personal_rating, activity, joined FROM member_stats "
                "WHERE snapshot_id = ? ORDER BY name", (snapshot_id,)
            ).fetchall()
            snapshots.append({
                "tag": tag, "day": day, "fetched_at": fetched_at,
                "members_count": len(members),
                "members": [
                    {"name": name, "rank": rank, "personal_rating": rating,
                     "activity": activity, "joined": joined}
                    for name, rank, rating, activity, joined in members
                ],
            })
    if not snapshots:
        raise ValueError(tr("No history to export."))
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps({
        "format": HISTORY_BACKUP_FORMAT,
        "version": HISTORY_BACKUP_VERSION,
        "snapshots": snapshots,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return destination


def import_history(source: Path, path: Path = HISTORY_DB) -> int:
    source, path = Path(source), Path(path)
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
        entries = _backup_entries(payload)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ValueError(tr("Invalid history backup.")) from None
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(HISTORY_SCHEMA)
        with db:
            for entry in entries:
                _write_snapshot(db, entry)
    return len(entries)


def load_history(tag: str, path: Path = HISTORY_DB) -> list[tuple]:
    """[(date, {name: {"rating": int|None, "activity": int|None}}), ...],
    oldest first."""
    if not path.exists():
        return []
    days: dict[str, dict] = {}
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute(
            "SELECT s.day, m.name, m.personal_rating, m.activity FROM snapshots s "
            "JOIN member_stats m ON m.snapshot_id = s.id "
            "WHERE s.tag = ? ORDER BY s.day", (tag.lower(),)
        )
        for day, name, rating, activity in rows:
            days.setdefault(day, {})[name] = {"rating": rating, "activity": activity}
    return [(dt.date.fromisoformat(d), members) for d, members in days.items()]


def roster_changes(history: list[tuple]) -> list[tuple]:
    """[(date, joined names, left names), ...], newest first."""
    changes = []
    for (_, before), (day, after) in zip(history, history[1:]):
        joined = sorted(after.keys() - before.keys(), key=str.lower)
        left = sorted(before.keys() - after.keys(), key=str.lower)
        if joined or left:
            changes.append((day, joined, left))
    return changes[::-1]


def _mean(values) -> float | None:
    values = [v for v in values if v]  # zero / missing do not count
    return sum(values) / len(values) if values else None


def average_activity(members: dict):
    """Mean activity of the members that have some."""
    return _mean(m["activity"] for m in members.values())


def average_rating(members: dict):
    return _mean(m["rating"] for m in members.values())


def active_count(members: dict) -> int:
    return sum(1 for m in members.values() if m["activity"])


def inactive_since(history: list[tuple]) -> dict:
    """{name: first recorded day of the current run of zero activity}, for the
    members at zero in the latest snapshot. A day without a snapshot is not
    guessed: the run starts at the first recorded zero."""
    since: dict = {}
    if not history:
        return since
    for name, stats in history[-1][1].items():
        if stats["activity"] != 0:
            continue
        start = history[-1][0]
        for day, members in reversed(history[:-1]):
            earlier = members.get(name)
            if earlier is None or earlier["activity"] != 0:
                break
            start = day
        since[name] = start
    return since


def is_complete(data: dict) -> bool:
    """False when members announced by the page are missing from the list."""
    return len(data["members"]) >= data["members_count"]


def evolution(members: list, history: list, today: dt.date, days: int | None = None):
    """Change between the current members and an earlier record: the last one
    before ``today``, or (``days``) the latest one at least that many days old,
    falling back to the oldest record. None when there is no earlier record."""
    earlier = [(d, m) for d, m in history if d < today]
    if not earlier:
        return None
    if days:
        old = [x for x in earlier if x[0] <= today - dt.timedelta(days=days)]
        since, before = old[-1] if old else earlier[0]
    else:
        since, before = earlier[-1]
    current = {m["name"] for m in members}
    active = [m["activity"] for m in members if m["activity"]]
    previous_avg = average_activity(before)
    return {
        "since": since,
        "joined": sorted(current - before.keys(), key=str.lower),
        "left": sorted(before.keys() - current, key=str.lower),
        "avg_change": (sum(active) / len(active) - previous_avg
                       if active and previous_avg is not None else None),
    }


def format_evolution(ev: dict) -> str:
    """One line: 'Since 04 Dec: arrivals 3, departures 2, average activity +120'."""
    values = dict(date=fmt_day_month_abbr(ev["since"]),
                  arrivals=len(ev["joined"]), departures=len(ev["left"]))
    if ev["avg_change"] is None:
        return tr("Since {date}: arrivals {arrivals}, departures {departures}", **values)
    return tr("Since {date}: arrivals {arrivals}, departures {departures}, "
              "average activity {change}", change=f"{ev['avg_change']:+,.0f}", **values)


def sre_ranking(members: list[dict]) -> list[tuple[int, dict]]:
    """[(position, member)] by personal clan rating, highest first. A rating
    above 0 means the member played this season; the others are left out.
    Equal ratings share a position (1, 2, 2, 4)."""
    played = sorted((m for m in members if m["personal_rating"]),
                    key=lambda m: (-m["personal_rating"], m["name"].casefold()))
    ranking, position, previous = [], 0, None
    for index, m in enumerate(played, 1):
        if m["personal_rating"] != previous:
            position, previous = index, m["personal_rating"]
        ranking.append((position, m))
    return ranking


def build_season_report(data: dict, history: list[tuple], schedule: dict) -> dict:
    start, end = schedule["season_start"], schedule["season_end"]
    season_history = [(day, members) for day, members in history if start <= day <= end]
    current = {m["name"]: m for m in data["members"]}
    first = season_history[0][1] if season_history else {}
    active_days = {name: 0 for name in current}
    for _, members in season_history:
        for name, stats in members.items():
            if stats["activity"]:
                active_days[name] = active_days.get(name, 0) + 1
    participants = [m for m in data["members"]
                    if m["activity"] or active_days.get(m["name"], 0)]
    recorded = len(season_history)
    threshold = max(1, recorded // 2)
    regular = [m for m in participants if active_days.get(m["name"], 0) >= threshold]
    arrivals = sorted(current.keys() - first.keys(), key=str.lower) if season_history else []
    departures = sorted(first.keys() - current.keys(), key=str.lower) if season_history else []
    ranking = [{"position": position, "name": m["name"],
                "rating": m["personal_rating"]} for position, m in sre_ranking(data["members"])]
    report = {
        "format": "wt-platoon-season-report",
        "version": 1,
        "tag": data["tag"],
        "name": data["name"] or data["tag"],
        "season_start": start.isoformat(),
        "season_end": end.isoformat(),
        "recorded_days": recorded,
        "members_count": len(data["members"]),
        "participants": len(participants),
        "participation_rate": (round(100 * len(participants) / len(data["members"]), 1)
                               if data["members"] else 0.0),
        "regular_members": len(regular),
        "regular_threshold_days": threshold,
        "arrivals": arrivals,
        "departures": departures,
        "ranking": ranking,
        "members": [
            {"name": m["name"], "active_days": active_days.get(m["name"], 0),
             "activity": m["activity"], "personal_rating": m["personal_rating"]}
            for m in sorted(data["members"], key=lambda member: member["name"].casefold())
        ],
    }
    vector = data.get("wtvector") or {}
    if vector.get("clan"):
        report["wtvector"] = {
            "clan": vector["clan"],
            "records": vector.get("records") or [],
        }
    if schedule.get("source") == "wtvector":
        report["calendar"] = {
            "source": "wtvector",
            "current_week": schedule.get("current_week"),
            "sessions": schedule.get("sessions") or [],
        }
    return report


def export_season_report(destination: Path, data: dict, history: list[tuple],
                         schedule: dict) -> Path:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(
        build_season_report(data, history, schedule), ensure_ascii=False, indent=2
    ), encoding="utf-8")
    return destination


def _ics_escape(value) -> str:
    return (str(value).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n"))


def _ics_fold(line: str) -> list[str]:
    parts, current = [], ""
    for char in line:
        if len((current + char).encode("utf-8")) > 75:
            parts.append(current)
            current = " " + char
        else:
            current += char
    parts.append(current)
    return parts


def _ics_event(uid: str, summary: str, description: str, start: dt.date,
               end: dt.date, stamp: str) -> list[str]:
    return [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{stamp}",
        f"DTSTART;VALUE=DATE:{start:%Y%m%d}",
        f"DTEND;VALUE=DATE:{end + dt.timedelta(days=1):%Y%m%d}",
        f"SUMMARY:{_ics_escape(summary)}",
        f"DESCRIPTION:{_ics_escape(description)}",
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{_ics_escape(summary)}",
        "TRIGGER;VALUE=DURATION:-P1D",
        "END:VALARM",
        "END:VEVENT",
    ]


def _ics_timestamp(value: str) -> str:
    parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _ics_timed_event(uid: str, summary: str, description: str, start: str,
                     end: str, stamp: str, reminder: str = "-P1D") -> list[str]:
    return [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{stamp}",
        f"DTSTART:{_ics_timestamp(start)}",
        f"DTEND:{_ics_timestamp(end)}",
        f"SUMMARY:{_ics_escape(summary)}",
        f"DESCRIPTION:{_ics_escape(description)}",
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{_ics_escape(summary)}",
        f"TRIGGER;VALUE=DURATION:{reminder}",
        "END:VALARM",
        "END:VEVENT",
    ]


def season_ics(schedule: dict) -> str:
    fetched = dt.datetime.fromisoformat(schedule["fetched_at"])
    if fetched.tzinfo is None:
        fetched = fetched.replace(tzinfo=dt.timezone.utc)
    stamp = fetched.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    title = schedule.get("title") or "Squadron Battles"
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//WT-Platoon//Season//EN",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{_ics_escape(title)}",
    ]
    weeks = schedule.get("weeks") or []
    if not weeks:
        start, end = schedule["season_start"], schedule["season_end"]
        lines += _ics_event(f"wt-platoon-season-{start}-{end}@wt-platoon.local",
                            title, title, start, end, stamp)
    for week in weeks:
        if week["num"] is not None:
            summary = tr("Week {num} — Max BR {br}", num=week["num"], br=f"{week['br']:g}")
            suffix = f"week-{week['num']}"
        else:
            summary = tr("End of season — Max BR {br}", br=f"{week['br']:g}")
            suffix = "end-of-season"
        start, end = week["start"], week["end"]
        uid = (f"wt-platoon-{schedule['season_start']}-{start}-{end}-{suffix}"
               "@wt-platoon.local")
        if week.get("starts_at") and week.get("ends_at"):
            lines += _ics_timed_event(
                uid, summary, title, week["starts_at"], week["ends_at"], stamp)
        else:
            lines += _ics_event(uid, summary, title, start, end, stamp)
    for index, session in enumerate(schedule.get("sessions") or []):
        start_at = session.get("startsAt")
        end_at = session.get("endsAt")
        if not start_at or not end_at:
            continue
        region = session.get("region") or ""
        summary = f"{title} — {region}" if region else title
        uid_part = re.sub(r"[^A-Za-z0-9]+", "-", f"{start_at}-{region}").strip("-")
        lines += _ics_timed_event(
            f"wt-platoon-session-{index}-{uid_part}@wt-platoon.local",
            summary, title, start_at, end_at, stamp, reminder="-PT1H")
    lines.append("END:VCALENDAR")
    folded = [part for line in lines for part in _ics_fold(line)]
    return "\r\n".join(folded) + "\r\n"


def export_season_calendar(destination: Path, schedule: dict) -> Path:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as fh:
        fh.write(season_ics(schedule))
    return destination


def recorded_days(history: list, start: dt.date) -> int:
    """Number of recorded days from ``start`` on."""
    return sum(1 for day, _ in history if day >= start)


def inactivity_report(members: list, history: list, limit: int) -> list[dict]:
    """Members at zero activity for ``limit`` or more recorded days in a row,
    longest first. ``last_active`` is the last recorded day with some activity
    (None if none was recorded since the history started)."""
    if not history:
        return []
    since = inactive_since(history)
    last_seen: dict = {}
    for day, snapshot in history:
        for name, stats in snapshot.items():
            if stats["activity"]:
                last_seen[name] = (day, stats["activity"])
    report = []
    for m in members:
        start = since.get(m["name"])
        if m["activity"] != 0 or start is None:
            continue
        days = recorded_days(history, start)
        if days < limit:
            continue
        seen = last_seen.get(m["name"])
        report.append({
            "name": m["name"], "rank": m["rank"], "joined": m["joined"],
            "days": days, "since": start,
            "last_active": seen[0] if seen else None,
            "last_points": seen[1] if seen else None,
        })
    report.sort(key=lambda r: (-r["days"], r["name"].casefold()))
    return report


def export_dir() -> Path:
    """Where CSV files go: the home folder, or Downloads in the Flatpak sandbox,
    which cannot write to the rest of it."""
    if not IN_FLATPAK:
        return Path.home()
    downloads = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
    return Path(downloads or Path.home() / "Downloads")


def csv_safe(value):
    """Stop a spreadsheet from running a name such as "=cmd" as a formula."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def iso_date(text: str) -> str:
    """'03.12.2026' -> '2026-12-03' (unchanged if it is not that format)."""
    try:
        return dt.datetime.strptime(text, "%d.%m.%Y").date().isoformat()
    except (TypeError, ValueError):
        return text or ""


def draw_line_chart(cr, width, height, points):
    """Line chart of [(date, value or None), ...]; None leaves a gap."""
    values = [v for _, v in points if v is not None]
    cr.set_font_size(11)
    cr.set_source_rgba(0.55, 0.55, 0.55, 1.0)
    if not values:
        cr.move_to(12, height / 2)
        cr.show_text(tr("No data yet"))
        return
    left, right, top, bottom = 56, 16, 16, 28
    low, high = min(values), max(values)
    if low == high:
        low, high = low - 1, high + 1
    first, last = points[0][0], points[-1][0]
    span = (last - first).days

    def xy(day, value):
        fx = (day - first).days / span if span else 0.5
        return (left + fx * (width - left - right),
                top + (high - value) / (high - low) * (height - top - bottom))

    cr.set_line_width(1.0)
    for value in (low, (low + high) / 2, high):
        y = xy(first, value)[1]
        cr.set_source_rgba(0.55, 0.55, 0.55, 0.3)
        cr.move_to(left, y)
        cr.line_to(width - right, y)
        cr.stroke()
        cr.set_source_rgba(0.55, 0.55, 0.55, 1.0)
        cr.move_to(6, y + 4)
        cr.show_text(f"{value:,.0f}")
    cr.move_to(left, height - 8)
    cr.show_text(fmt_day_month_abbr(first))
    if span:
        label = fmt_day_month_abbr(last)
        cr.move_to(width - right - cr.text_extents(label)[2], height - 8)
        cr.show_text(label)

    cr.set_source_rgba(0.43, 0.29, 1.0, 1.0)
    cr.set_line_width(2.0)
    drawing = False
    for day, value in points:
        if value is None:
            drawing = False
            continue
        (cr.line_to if drawing else cr.move_to)(*xy(day, value))
        drawing = True
    cr.stroke()
    for day, value in points:
        if value is not None:
            cr.new_sub_path()
            cr.arc(*xy(day, value), 3, 0, 6.2832)
    cr.fill()


# --------------------------------------------------------------------------- #
# warthunder.com scraping                                                     #
# --------------------------------------------------------------------------- #

def _to_int(text: str):
    try:
        return int(text.replace(",", "").replace(" ", "")
                    .replace("\u00a0", "").replace("'", "")
                    .replace(".", "").strip())
    except (TypeError, ValueError):
        return None


def _normalize_rank(text: str) -> str:
    """The site sometimes shows a raw translation key: "clan/sergeant"."""
    if text.startswith("clan/"):
        key = text[len("clan/"):]
        return RANK_KEYS.get(key, key.capitalize())
    return text


def _parse_table(soup: BeautifulSoup) -> list[dict]:
    """Primary parser: real <tr>/<td> rows.

    Column layout (warthunder.com claninfo, EN):
      [#, nickname, personal clan rating, activity, rank, date of entry]
    """
    members = []
    for table_row in soup.select("tr"):
        tds = table_row.find_all("td")
        if len(tds) < 5:
            continue
        cells = [td.get_text(" ", strip=True) for td in tds]
        if not cells[0].isdigit():
            continue
        cells[-2] = _normalize_rank(cells[-2])
        if not DATE_RE.fullmatch(cells[-1]) or cells[-2] not in RANKS:
            continue
        link = tds[1].select_one('a[href*="userinfo"]')
        name = (link or tds[1]).get_text(" ", strip=True)
        if not name:
            continue
        nums = [n for n in (_to_int(c) for c in cells[2:-2]) if n is not None]
        members.append({
            "name": name,
            "rank": cells[-2],
            "personal_rating": nums[0] if nums else None,
            "activity": nums[1] if len(nums) >= 2 else None,
            "joined": cells[-1],
        })
    return members


def _parse_text(soup: BeautifulSoup) -> list[dict]:
    """Fallback parser: markup-independent, walks stripped text tokens."""
    lines = [
        _normalize_rank(ln) for ln in (s.strip() for s in soup.stripped_strings)
        if ln and not JUNK_LINE_RE.search(ln)
    ]
    members = []
    expected_idx = 1
    buf: list[str] = []

    def close_record(buf_lines: list[str]):
        nonlocal expected_idx
        if len(buf_lines) < 3:
            return
        if buf_lines[-2] not in RANKS or not DATE_RE.fullmatch(buf_lines[-1]):
            return
        rec = buf_lines[:-2]
        rank, date = buf_lines[-2], buf_lines[-1]
        nums = []
        while rec and rec[-1].isdigit() and len(nums) < 2:
            nums.insert(0, int(rec.pop()))
        if not nums:
            return
        # the row number; a little further on if rows could not be read, so that
        # one bad row does not hide all the following ones
        numbers = [(i, int(tok)) for i, tok in enumerate(rec) if tok.isdigit()]
        found = (next((x for x in numbers if x[1] == expected_idx), None)
                 or next((x for x in numbers
                          if expected_idx < x[1] <= expected_idx + 20), None))
        if found is None:
            return
        idx_pos, idx = found
        name = " ".join(rec[idx_pos + 1:]).strip()
        if not name:
            return
        members.append({
            "name": name,
            "rank": rank,
            "personal_rating": nums[0],
            "activity": nums[1] if len(nums) >= 2 else None,
            "joined": date,
        })
        expected_idx = idx + 1

    for line in lines:
        buf.append(line)
        if DATE_RE.fullmatch(line):
            close_record(buf)
            buf = []

    return members


def _parse_description(soup: BeautifulSoup) -> str:
    """Squadron description, one line per text block ("" if not found).

    Tries the known containers first, then takes the text found between the
    player count and the creation date / statistics, whatever the markup.
    """
    node = soup.select_one(".clan-info-description, .squadron-info__description")
    if node:
        return node.get_text("\n", strip=True)

    lines = list(soup.stripped_strings)
    start = next(
        (i for i, ln in enumerate(lines) if ln.startswith("Number of players")),
        None,
    )
    if start is None:
        return ""
    # the count may sit in its own text node, right after the label
    start += 1
    if start < len(lines) and lines[start].isdigit():
        start += 1
    for end in range(start, len(lines)):
        if DESCRIPTION_END_RE.match(lines[end]):
            return "\n".join(lines[start:end])
    return ""  # no known end marker: better nothing than the whole page


def fetch_squadron(tag: str) -> dict:
    """Fetch and parse the public claninfo page for a squadron tag."""
    url = f"https://warthunder.com/en/community/claninfo/{quote(tag)}"
    resp = requests.get(url, headers=UA, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    members = _parse_table(soup) or _parse_text(soup)
    if not members:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            DEBUG_HTML.write_bytes(resp.content)
        except Exception:
            pass
        raise ValueError(
            tr("No members parsed (HTTP {status}, {size} bytes). "
               "Raw page saved to {path}.", status=resp.status_code,
               size=len(resp.content), path=DEBUG_HTML)
        )

    page_text = soup.get_text(" ", strip=True)
    pm = re.search(r"Number of players:\s*(\d+)", page_text)
    m = re.search(r"\[=[^\]]+\]=\s*\S+", page_text)
    h1 = soup.select_one("h1")

    return {
        "tag": tag,
        "name": (m.group(0) if m else (h1.get_text(" ", strip=True) if h1 else "")),
        "members_count": int(pm.group(1)) if pm else len(members),
        "description": _parse_description(soup),
        "members": members,
        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }


SQUADRON_CACHE_LOCK = threading.Lock()


def _read_squadron_cache(path: Path) -> dict:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    if isinstance(raw.get("squadrons"), dict):
        return raw["squadrons"]
    if raw.get("tag"):
        return {str(raw["tag"]).lower(): raw}
    return {}


def cached_squadron(tag: str, path: Path = SQUADRON_CACHE, now=None):
    """Return fresh cached data for ``tag``, including the legacy single-tag file."""
    if not isinstance(tag, str):
        return None
    with SQUADRON_CACHE_LOCK:
        data = _read_squadron_cache(path).get(tag.lower())
    if not isinstance(data, dict):
        return None
    try:
        fetched = dt.datetime.fromisoformat(data["fetched_at"])
        age = ((now or dt.datetime.now(dt.timezone.utc)) - fetched).total_seconds()
        if data["tag"].lower() == tag.lower() and 0 <= age < REFRESH_COOLDOWN:
            return data
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def store_squadron(data: dict, path: Path = SQUADRON_CACHE) -> None:
    """Add or replace one squadron in the shared cache file."""
    with SQUADRON_CACHE_LOCK:
        cache = _read_squadron_cache(path)
        cache[data["tag"].lower()] = data
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"squadrons": cache}), encoding="utf-8")
        except OSError:
            pass


def enrich_with_wtvector(data: dict, cfg: dict, client: WTVectorClient | None = None) -> dict:
    """Add optional public WTVector data without changing the saved snapshot."""
    result = dict(data)
    result.pop("wtvector", None)
    result.pop("wtvector_error", None)
    if not cfg.get("wtvector_enabled"):
        return result
    client = client or WTVectorClient()
    vector = {
        "clan": None,
        "clan_leaders": [],
        "records": [],
        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }
    errors = []
    try:
        vector["clan"] = client.get_squadron(data["tag"])
    except Exception as exc:
        errors.append(str(exc))
    try:
        vector["clan_leaders"] = client.get_clan_leaderboard()
    except Exception as exc:
        errors.append(str(exc))
    try:
        vector["records"] = wtvector_record_boards(client.get_records())
    except Exception as exc:
        errors.append(str(exc))
    if errors:
        vector["error"] = "; ".join(errors)
    result["wtvector"] = vector
    return result


# --------------------------------------------------------------------------- #
# Squadron Battles season schedule (forum.warthunder.com RSS)                 #
# --------------------------------------------------------------------------- #

def _resolve_season_feed_url() -> str:
    """Find the latest 'Season Schedule for Squadron Battles' topic on the
    forum (Discourse search API). Falls back to the pinned URL constant."""
    try:
        resp = requests.get(SEASON_FEED_SEARCH, headers=UA, timeout=20)
        resp.raise_for_status()
        topics = resp.json().get("topics") or []
        if topics:
            t = topics[0]
            slug, tid = t.get("slug"), t.get("id")
            if slug and tid:
                return f"https://forum.warthunder.com/t/{slug}/{tid}.rss"
    except Exception:
        pass
    return SEASON_FEED_URL


def _year_for(month: int, ref_year: int, ref_month: int) -> int:
    """Resolve a yearless DD.MM date against the season reference dates.
    Seasons may span a year boundary (e.g. 12.2026 -> 01.2027)."""
    if month - ref_month >= 6:   # month far before reference -> previous year
        return ref_year - 1
    if ref_month - month >= 6:   # month far after reference -> next year
        return ref_year + 1
    return ref_year


def fetch_forum_schedule() -> dict:
    """Fetch and parse the current SQB season schedule from the forum RSS."""
    url = _resolve_season_feed_url()
    resp = requests.get(url, headers=UA, timeout=20)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    items = root.findall("channel/item")
    if not items:
        raise ValueError(tr("RSS feed has no item"))
    # a topic feed lists the newest post first: replies must not hide the
    # opening post, which holds the schedule
    item = next((i for i in reversed(items)
                 if WEEK_RE.search(i.findtext("description") or "")), items[0])
    title = (item.findtext("title") or "").strip()
    description = (item.findtext("description") or "").strip()

    tm = TITLE_DATES_RE.search(title)
    if not tm:
        raise ValueError(
            tr("Could not parse season dates from title: {title}", title=repr(title)))
    start_d, start_m = (int(x) for x in tm.group(1).split("."))
    end_d, end_m, end_y = (int(x) for x in tm.group(2).split("."))
    start_y = end_y if start_m <= end_m else end_y - 1
    season_start = dt.date(start_y, start_m, start_d)
    season_end = dt.date(end_y, end_m, end_d)

    weeks = []
    for wm in WEEK_RE.finditer(description):
        num, br, ws, we = wm.groups()
        ws_d, ws_m = (int(x) for x in ws.split("."))
        we_d, we_m = (int(x) for x in we.split("."))
        weeks.append({
            "num": int(num),
            "br": float(br),
            "start": dt.date(_year_for(ws_m, start_y, start_m), ws_m, ws_d),
            "end": dt.date(_year_for(we_m, start_y, start_m), we_m, we_d),
            "tail": False,
        })
    for tm2 in TAIL_WEEK_RE.finditer(description):
        br, ws, we = tm2.groups()
        ws_d, ws_m = (int(x) for x in ws.split("."))
        we_d, we_m = (int(x) for x in we.split("."))
        weeks.append({
            "num": None,
            "br": float(br),
            "start": dt.date(_year_for(ws_m, start_y, start_m), ws_m, ws_d),
            "end": dt.date(_year_for(we_m, start_y, start_m), we_m, we_d),
            "tail": True,
        })

    weeks.sort(key=lambda w: (w["start"], w["num"] if w["num"] is not None else 99))

    return {
        "title": title,
        "source_url": url,
        "season_start": season_start,
        "season_end": season_end,
        "weeks": weeks,
        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }


def parse_season_file(content: dict) -> dict:
    """Schedule from the content of data/season.json. ValueError if invalid."""
    day = dt.date.fromisoformat
    try:
        start, end = day(content["season_start"]), day(content["season_end"])
        weeks, num = [], 0
        for entry in sorted(content.get("weeks", []), key=lambda w: w["start"]):
            tail = bool(entry.get("end_of_season", False))
            num += not tail
            week = {"num": None if tail else num, "br": float(entry["br"]),
                    "start": day(entry["start"]), "end": day(entry["end"]),
                    "tail": tail}
            if not start <= week["start"] <= week["end"] <= end:
                raise ValueError(f"week outside of the season: {entry}")
            weeks.append(week)
        if start > end:
            raise ValueError("season_start is after season_end")
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"invalid season file: {exc!r}") from None
    return {
        "title": f"Squadron Battles ({start:%d.%m} - {end:%d.%m.%Y})",
        "source_url": SEASON_FILE_URL,
        "season_start": start,
        "season_end": end,
        "weeks": weeks,
        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }


def fetch_file_schedule() -> dict:
    resp = requests.get(SEASON_FILE_URL, headers=UA, timeout=20)
    resp.raise_for_status()
    return parse_season_file(resp.json())


def fetch_wtvector_schedule(client: WTVectorClient | None = None) -> dict:
    client = client or WTVectorClient()
    return parse_wtvector_schedule(client.get_schedule())


def fetch_season_schedule(today: dt.date | None = None, use_wtvector: bool = False,
                          client: WTVectorClient | None = None) -> dict:
    """Load the schedule, optionally preferring public WTVector data.

    The forum and GitHub file remain the fallback when WTVector is disabled,
    unavailable, or still calculating.
    """
    today = today or dt.date.today()
    vector = None
    if use_wtvector:
        try:
            vector = fetch_wtvector_schedule(client)
            if vector["season_end"] >= today:
                return vector
        except Exception as exc:
            print(f"Could not read the season schedule from WTVector: {exc}")
    forum = None
    try:
        forum = {**fetch_forum_schedule(), "source": "forum", "forum_failed": False}
        if forum["season_end"] >= today:
            return forum
    except Exception as exc:
        print(f"Could not read the season schedule from the forum: {exc}")
    try:
        saved = fetch_file_schedule()
    except (requests.RequestException, ValueError) as exc:
        if vector is not None:
            return vector
        if forum:
            return forum
        print(f"Could not read the season file: {exc}")
        raise ValueError(tr("War Thunder forum and GitHub file unavailable.")) from None
    if forum and saved["season_end"] <= forum["season_end"]:
        return forum
    if vector is not None and saved["season_end"] < vector["season_end"]:
        return vector
    return {**saved, "source": "file", "forum_failed": forum is None}


def season_alert(schedule: dict, today: dt.date | None = None) -> str | None:
    """Warning to show about the season dates, or None."""
    today = today or dt.date.today()
    if schedule["season_end"] < today:
        return tr("Season dates are out of date. New dates are announced on Discord.")
    if schedule["forum_failed"]:
        return tr("War Thunder forum unavailable: season dates come from GitHub.")
    return None


# --------------------------------------------------------------------------- #
# Discord webhook (manual send of the general squadron stats)                 #
# --------------------------------------------------------------------------- #

DISCORD_WEBHOOK_RE = re.compile(
    r"https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+"
)


ALERT_CRITICAL = 20   # points: "critical" below this
ALERT_WATCH = 100     # points: "to watch" from ALERT_CRITICAL up to this
DISCORD_LIST_MAX = 20
_MD_SPECIAL_RE = re.compile(r"([\\*_`~|>#\[\]()])")


def _discord_text(text: str) -> str:
    """Neutralise Markdown in text that comes from the web."""
    return _MD_SPECIAL_RE.sub(r"\\\1", text)


def _alert_embed(group: list, title: str, summary: str, color: int,
                 names: bool) -> dict:
    """One embed listing a group of members, one line each (names only when
    allowed)."""
    group = sorted(group, key=lambda m: (m["activity"], m["name"].lower()))
    lines = [summary, ""]
    if names:
        shown = group[:DISCORD_LIST_MAX]
        width = max(len(f"{m['activity']:,}") for m in shown)  # aligned points
        for m in shown:
            points = tr("{points} pts", points=f"{m['activity']:,}".rjust(width))
            lines.append(f"`{points}` **{_discord_text(m['name'])}** · "
                         f"{rank_label(m['rank'])}")
        if len(group) > DISCORD_LIST_MAX:
            lines.append(tr("+{count} more", count=len(group) - DISCORD_LIST_MAX))
    else:
        counts = ((rank, sum(1 for m in group if m["rank"] == rank)) for rank in RANKS)
        lines.append(" · ".join(f"{rank_label(r)}: {n}" for r, n in counts if n))
    return {"title": title, "description": "\n".join(lines), "color": color}


def build_discord_payload(data: dict, history: list | None = None,
                          names: bool = False, weekly: bool = False) -> dict:
    """Summary embed plus activity alerts. Member names are only included
    when ``names`` is true (a setting, off by default)."""
    members = data["members"]
    stamp = data["fetched_at"]
    activities = [m["activity"] for m in members if m["activity"] is not None]
    active = [a for a in activities if a > 0]
    average = sum(active) / len(active) if active else 0
    counts = ((rank, sum(1 for m in members if m["rank"] == rank)) for rank in RANKS)
    ranks = " · ".join(f"{rank_label(r)}: {n}" for r, n in counts if n)
    fields = [
        (tr("Members"), str(data["members_count"])),
        (tr("With activity"), str(len(active))),
        (tr("No activity"), str(len(activities) - len(active))),
        (tr("Avg activity"), f"{average:,.0f}"),
        (tr("Max activity"), f"{max(active, default=0):,}"),
    ]
    # change since the last record before today (weekly: about a week ago)
    today = dt.date.fromisoformat(stamp[:10])
    # (an incomplete list would report the missing members as departures)
    ev = (evolution(members, history or [], today, 7 if weekly else None)
          if is_complete(data) else None)
    joined, left = (ev["joined"], ev["left"]) if ev else ([], [])
    # Discord puts three inline fields per row
    if ev and ev["avg_change"] is not None:
        fields.append((tr("Avg change"), f"{ev['avg_change']:+,.0f}"))
    if ev:
        fields.append((tr("Arrivals"), str(len(joined))))
        fields.append((tr("Departures"), str(len(left))))
    ratings = [m["personal_rating"] for m in members if m["personal_rating"]]
    if ratings:  # personal rating only counts during SRE
        fields.append((tr("Avg SRE rating"), f"{sum(ratings) / len(ratings):,.0f}"))

    vector = data.get("wtvector") or {}
    clan = vector.get("clan")
    if clan:
        fields.extend([
            (f"WTVector · {tr('Rating')}", f"{clan['rating']:,}"),
            (f"WTVector · {tr('Battles')}", f"{clan['battles']:,}"),
            (f"WTVector · {tr('Wins')}", f"{clan['wins']:,}"),
            (f"WTVector · {tr('Win rate')}", f"{clan['win_rate']:.1f} %"),
            (f"WTVector · {tr('Members')}", str(clan["players"])),
        ])
        if clan.get("rank"):
            fields.append((
                f"WTVector · {tr('Rank')}",
                f"{clan['rank']}/{clan['clans_count']}",
            ))

    embeds = [{
        "title": (data["name"] or data["tag"])[:256],
        "color": 0x6D4AFF,
        "fields": [{"name": n, "value": v, "inline": True} for n, v in fields]
        + ([{"name": tr("Ranks"), "value": ranks, "inline": False}] if ranks else []),
    }]
    if weekly and ev:
        embeds[0]["description"] = tr("Weekly summary since {date}",
                                      date=fmt_day_month_abbr(ev["since"]))
    critical = [m for m in members
                if m["activity"] is not None and m["activity"] < ALERT_CRITICAL]
    watch = [m for m in members
             if m["activity"] is not None and ALERT_CRITICAL <= m["activity"] < ALERT_WATCH]
    if critical:
        embeds.append(_alert_embed(
            critical, tr("🚨 Critical activity alert"),
            tr("Members below {limit} points: {count}", limit=ALERT_CRITICAL,
               count=len(critical)),
            0xED4245, names))
    if watch:
        embeds.append(_alert_embed(
            watch, tr("👀 Monitoring needed"),
            tr("Members between {low} and {high} points: {count}",
               low=ALERT_CRITICAL, high=ALERT_WATCH - 1, count=len(watch)),
            0xFAA61A, names))
    if not critical and not watch:
        embeds.append({
            "title": tr("✅ No alert"),
            "description": tr("Every member has at least {limit} points.",
                              limit=ALERT_WATCH),
            "color": 0x57F287})
    if names and (joined or left):
        lines = [f"➕ {_discord_text(n)}" for n in joined[:DISCORD_LIST_MAX]]
        lines += [f"➖ {_discord_text(n)}" for n in left[:DISCORD_LIST_MAX]]
        embeds.append({"title": tr("Arrivals and departures"),
                       "description": "\n".join(lines), "color": 0x3498DB})
    # one signature for the whole message, under the last embed
    embeds[-1].update(footer={"text": "WT-Platoon"}, timestamp=stamp)
    return {
        "allowed_mentions": {"parse": []},  # web text must never ping anyone
        "embeds": embeds,
    }


def send_discord(webhook: str, data: dict, history: list | None = None,
                 names: bool = False, weekly: bool = False) -> None:
    """Post the stats. Errors never contain the webhook URL (it is a secret)."""
    if not DISCORD_WEBHOOK_RE.fullmatch(webhook):
        raise ValueError(tr("Invalid Discord webhook URL."))
    try:
        resp = requests.post(webhook, json=build_discord_payload(data, history, names, weekly),
                             timeout=20, allow_redirects=False)
    except requests.RequestException:
        raise ValueError(tr("Could not reach Discord.")) from None
    if not 200 <= resp.status_code < 300:
        raise ValueError(
            tr("Discord refused the message (HTTP {status}).", status=resp.status_code))


WEEKLY_STATE = HISTORY_DB.parent / "discord_weekly.json"
WEEKLY_INTERVAL_DAYS = 7
SUMMARY_STATE_LOCK = threading.Lock()


def _read_summary_state(path: Path) -> dict:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _summary_last(path: Path, tag: str | None = None) -> dt.date | None:
    with SUMMARY_STATE_LOCK:
        raw = _read_summary_state(path)
    if isinstance(raw.get("tags"), dict) and tag is None:
        dates = []
        for value in raw["tags"].values():
            try:
                dates.append(dt.date.fromisoformat(value))
            except (TypeError, ValueError):
                pass
        return max(dates) if dates else None
    if isinstance(raw.get("tags"), dict):
        value = raw["tags"].get(tag.lower())
    else:
        value = raw.get("last")
        if tag is not None and raw.get("tag") and str(raw["tag"]).lower() != tag.lower():
            value = None
    try:
        return dt.date.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None


def _mark_summary_sent(path: Path, tag: str, day: dt.date) -> None:
    with SUMMARY_STATE_LOCK:
        raw = _read_summary_state(path)
        if not isinstance(raw.get("tags"), dict):
            legacy = raw.get("last")
            legacy_tag = raw.get("tag") or tag
            raw = ({"tags": {str(legacy_tag).lower(): legacy}} if legacy
                   else {"tags": {}})
        raw.pop("last", None)
        raw.pop("tag", None)
        raw["tags"][tag.lower()] = day.isoformat()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(raw), encoding="utf-8")
        except OSError:
            pass


def weekly_due(today: dt.date, path: Path = WEEKLY_STATE,
               tag: str | None = None) -> bool:
    last = _summary_last(path, tag)
    return last is None or (today - last).days >= WEEKLY_INTERVAL_DAYS


def send_weekly_if_due(cfg: dict, data: dict, history: list,
                       path: Path = WEEKLY_STATE, sender=None) -> bool:
    """Send the weekly summary when it is enabled and due. Returns True if sent;
    raises ValueError (without the webhook URL) when Discord cannot be reached."""
    webhook = cfg.get("discord_webhook", "")
    if not (cfg.get("discord_weekly") and webhook and is_complete(data)):
        return False  # incomplete: try again with the next fetch
    today = dt.date.fromisoformat(data["fetched_at"][:10])
    if not weekly_due(today, path, data["tag"]):
        return False
    (sender or send_discord)(webhook, data, history, bool(cfg.get("discord_names")),
                             weekly=True)
    _mark_summary_sent(path, data["tag"], today)
    return True


DAILY_STATE = HISTORY_DB.parent / "discord_daily.json"


def send_daily_if_due(cfg: dict, data: dict, history: list,
                      path: Path = DAILY_STATE, sender=None) -> bool:
    """Send the summary when it is enabled and none was sent today for this tag."""
    webhook = cfg.get("discord_webhook", "")
    if not (cfg.get("discord_daily") and webhook and is_complete(data)):
        return False
    day = dt.datetime.fromisoformat(data["fetched_at"]).astimezone().date()
    if _summary_last(path, data["tag"]) == day:
        return False
    (sender or send_discord)(webhook, data, history, bool(cfg.get("discord_names")))
    _mark_summary_sent(path, data["tag"], day)
    return True


def run_snapshot() -> int:
    """Record every configured squadron and send the summaries that are due."""
    cfg = load_config()
    set_language(cfg["language"])
    tags = squadron_tags(cfg)
    if not tags:
        print("wt-platoon: no squadron tag configured; open the app first.", file=sys.stderr)
        return 1
    failed = False
    wtvector_client = WTVectorClient()
    for tag in tags:
        try:
            data = cached_squadron(tag)
            if data is None:
                data = fetch_squadron(tag)
                store_squadron(data)
            data = enrich_with_wtvector(data, cfg, wtvector_client)
            saved = save_snapshot(data)
            history = load_history(tag)
            daily = send_daily_if_due(cfg, data, history)
            sent = send_weekly_if_due(cfg, data, history)
        except (ValueError, OSError, sqlite3.Error, requests.RequestException) as exc:
            print(f"wt-platoon: {tag}: {exc}", file=sys.stderr)
            failed = True
            continue
        print(f"wt-platoon: {tag}: {len(data['members'])} members"
              f"{'' if saved else ' (incomplete list, not recorded)'}"
              f"{', daily summary sent' if daily else ''}"
              f"{', weekly summary sent' if sent else ''}.")
    return 1 if failed else 0


# --------------------------------------------------------------------------- #
# First-run welcome dialog                                                    #
# --------------------------------------------------------------------------- #

WELCOME_TEXT = N_(
    "Enter your squadron tag below — it's the short identifier shown in "
    "brackets in War Thunder (e.g. PIXTO).\n"
    "Data is fetched from the public page on warthunder.com."
)


class WelcomeDialog(Adw.Dialog):
    """Shown at startup when no squadron tag is configured yet."""

    def __init__(self, app_window: "MainWindow"):
        super().__init__()
        self.app_window = app_window
        self.set_title(tr("Welcome to WT-Platoon"))
        self.set_child(self._build_content())
        self.set_follows_content_size(True)

    def _build_content(self) -> Gtk.Widget:
        header = Adw.HeaderBar(show_back_button=False)
        header.add_css_class("flat")

        heading = Gtk.Label()
        esc = GLib.markup_escape_text
        heading.set_markup(
            f"<span size='x-large' weight='bold'>"
            f"{esc(tr('Welcome to WT-Platoon'))}</span>\n"
            f"<span alpha='70%'>{esc(tr(WELCOME_TEXT))}</span>"
        )
        heading.set_justify(Gtk.Justification.CENTER)
        heading.set_margin_top(18)
        heading.set_margin_bottom(6)

        self.tag_row = Adw.EntryRow(title=tr("Squadron tag"))
        self.tag_row.set_show_apply_button(True)

        group = Adw.PreferencesGroup(margin_top=12, margin_bottom=6)
        group.add(self.tag_row)

        btn = Gtk.Button(label=tr("Save and fetch squadron"))
        btn.set_css_classes(["pill", "suggested-action"])
        btn.set_margin_top(12)
        btn.set_margin_bottom(24)
        btn.set_halign(Gtk.Align.CENTER)
        btn.connect("clicked", self._on_confirm)

        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_top=6, margin_bottom=12,
            margin_start=24, margin_end=24,
        )
        box.append(header)
        box.append(heading)
        clamp = Adw.Clamp(
            child=group, maximum_size=420, tightening_threshold=360
        )
        box.append(clamp)
        box.append(btn)

        self.tag_row.connect("apply", self._on_confirm)
        return box

    def _on_confirm(self, *args):
        tag = self.tag_row.get_text().strip()
        if not tag:
            self.tag_row.add_css_class("error")
            return
        set_squadron_tags(self.app_window.cfg, [tag], tag)
        save_config(self.app_window.cfg)
        self.app_window.refresh_squadron_picker()
        self.force_close()
        self.app_window.on_squadrons_changed()


# --------------------------------------------------------------------------- #
# Settings dialog                                                             #
# --------------------------------------------------------------------------- #

class SettingsDialog(Adw.PreferencesWindow):
    def __init__(self, app_window: "MainWindow"):
        super().__init__(transient_for=app_window, modal=True)
        self.app_window = app_window
        self.initial_tags = squadron_tags(app_window.cfg)
        self.initial_tag = app_window.cfg["squadron_tag"]
        self._updating_rows = False

        page = Adw.PreferencesPage(title=tr("General"))
        group = Adw.PreferencesGroup(
            title=tr("Squadron"),
            description=tr("Public tags used to fetch data from warthunder.com."),
        )
        self.tags_row = Adw.EntryRow(title=tr("Squadron tags"))
        self.tags_row.set_text(", ".join(self.initial_tags))
        self.tags_row.set_show_apply_button(True)
        self.active_row = Adw.ComboRow(title=tr("Active squadron"))
        self.active_row.set_model(Gtk.StringList.new(self.initial_tags))
        active_index = next((i for i, tag in enumerate(self.initial_tags)
                             if tag.casefold() == self.initial_tag.casefold()), 0)
        if self.initial_tags:
            self.active_row.set_selected(active_index)
        self.min_rating = Adw.SpinRow.new_with_range(0, 10000, 50)
        self.min_rating.set_title(tr("Low personal rating threshold"))
        self.min_rating.set_subtitle(
            tr("Members at or below this personal clan rating are flagged.")
        )
        self.min_rating.set_value(float(app_window.cfg["min_rating"]))
        self.inactive_days = Adw.SpinRow.new_with_range(1, 30, 1)
        self.inactive_days.set_title(tr("Inactivity alert (days)"))
        self.inactive_days.set_subtitle(
            tr("Members at zero activity for this many recorded days are "
               "counted in the list header.")
        )
        self.inactive_days.set_value(float(app_window.cfg["inactive_days"]))
        group.add(self.tags_row)
        group.add(self.active_row)
        group.add(self.inactive_days)
        group.add(self.min_rating)

        wtvector_group = Adw.PreferencesGroup(
            title=tr("WTVector (optional)"),
            description=tr(
                "Uses public WTVector data for the squadron dashboard, records and "
                "calendar. No API key is required; web sources remain the fallback."
            ),
        )
        self.wtvector_row = Adw.SwitchRow(
            title=tr("Use WTVector public data"),
            subtitle=tr("Dashboard, public records and timestamped SQB sessions."),
        )
        self.wtvector_row.set_active(bool(app_window.cfg.get("wtvector_enabled")))
        wtvector_group.add(self.wtvector_row)

        discord_group = Adw.PreferencesGroup(
            title=tr("Discord (optional)"),
            description=tr(
                "Webhook URL of the channel that receives the squadron stats. "
                "Keep it private. Nothing is sent unless you choose "
                "“Send stats to Discord” in the menu or turn on a summary below."
            ),
        )
        self.discord_row = Adw.PasswordEntryRow(title=tr("Webhook URL"))
        self.discord_row.set_text(app_window.cfg.get("discord_webhook", ""))
        discord_group.add(self.discord_row)
        self.discord_names = Adw.SwitchRow(
            title=tr("Include member names"),
            subtitle=tr("Lists the members under the activity thresholds, and arrivals "
                        "and departures. Names are public on warthunder.com but will "
                        "be posted on your server."),
        )
        self.discord_names.set_active(bool(app_window.cfg.get("discord_names")))
        discord_group.add(self.discord_names)
        self.discord_daily = Adw.SwitchRow(
            title=tr("Daily summary"),
            subtitle=tr("Sent automatically once a day when the squadron is fetched, also "
                        "in the background with “wt-platoon --snapshot”. Needs a webhook "
                        "URL."),
        )
        self.discord_daily.set_active(bool(app_window.cfg.get("discord_daily")))
        discord_group.add(self.discord_daily)
        self.discord_weekly = Adw.SwitchRow(
            title=tr("Weekly summary"),
            subtitle=tr("Sent automatically at most once every 7 days when the squadron "
                        "is fetched, also in the background with “wt-platoon --snapshot”. "
                        "Needs a webhook URL."),
        )
        self.discord_weekly.set_active(bool(app_window.cfg.get("discord_weekly")))
        discord_group.add(self.discord_weekly)

        systemd_group = Adw.PreferencesGroup(
            title=tr("Without the app open (systemd)"),
            description=tr(
                "A systemd user timer can run “wt-platoon --snapshot” once a day without "
                "any window: it records the data of the day and sends the Discord "
                "summaries that are turned on above (daily or weekly). To enable it, "
                "open a terminal in the source folder and follow the steps below."),
        )
        for title, command in (
            (tr("Install and enable it for your account"), "./install.sh --timer"),
            (tr("Or install it for all users"), "sudo make install-systemd"),
            (tr("Then enable it (only after installing for all users)"),
             "systemctl --user daemon-reload\n"
             "systemctl --user enable --now wt-platoon-snapshot.timer"),
            (tr("Check that it is active"),
             "systemctl --user list-timers wt-platoon-snapshot.timer"),
            (tr("Disable it"),
             "systemctl --user disable --now wt-platoon-snapshot.timer"),
        ):
            row = Adw.ActionRow(use_markup=False, title=title, subtitle=command)
            row.set_subtitle_selectable(True)
            systemd_group.add(row)
        systemd_group.set_visible(not IN_FLATPAK)  # no user units from a sandbox

        language_group = Adw.PreferencesGroup()
        self.language_codes = ["auto", *LANGUAGES]
        self.language_row = Adw.ComboRow(
            title=tr("Language"),
            subtitle=tr("Restart the app to apply the language."),
        )
        self.language_row.set_model(Gtk.StringList.new(
            [tr("Automatic"), *LANGUAGES.values()]))
        chosen = app_window.cfg.get("language", "auto")
        self.language_row.set_selected(
            self.language_codes.index(chosen) if chosen in self.language_codes else 0)
        language_group.add(self.language_row)
        self.updates_row = Adw.SwitchRow(
            title=tr("Check for updates at startup"),
            subtitle=tr("Asks GitHub whether a newer release exists. Nothing is "
                        "installed automatically."),
        )
        self.updates_row.set_active(bool(app_window.cfg.get("check_updates", True)))
        language_group.add(self.updates_row)

        background_group = Adw.PreferencesGroup(title=tr("Background"))
        self.background_row = Adw.SwitchRow(
            title=tr("Run in background"),
            subtitle=tr("Closing the window keeps WT-Platoon running with a system "
                        "tray icon, and the squadron is fetched regularly. On GNOME, "
                        "the AppIndicator extension is needed to see the icon."),
        )
        self.background_row.set_active(bool(app_window.cfg.get("background")))
        self.autostart_row = Adw.SwitchRow(
            title=tr("Start at login"),
            subtitle=tr("Starts hidden, in the tray, when you log in."),
        )
        self.autostart_row.set_active(bool(app_window.cfg.get("autostart")))
        self.autostart_row.set_sensitive(self.background_row.get_active())
        # a Flatpak cannot write the desktop's autostart entry
        self.autostart_row.set_visible(not IN_FLATPAK)
        self.fetch_hours = Adw.SpinRow.new_with_range(1, 24, 1)
        self.fetch_hours.set_title(tr("Fetch every (hours)"))
        self.fetch_hours.set_subtitle(
            tr("How often the squadron page is requested while the app runs "
               "in the background."))
        self.fetch_hours.set_value(float(app_window.cfg.get("fetch_hours", 6)))
        background_group.add(self.background_row)
        background_group.add(self.autostart_row)
        background_group.add(self.fetch_hours)

        page.add(group)
        page.add(wtvector_group)
        page.add(background_group)
        page.add(language_group)
        page.add(discord_group)
        page.add(systemd_group)
        self.add(page)

        self.tags_row.connect("apply", self._on_apply)
        self.active_row.connect("notify::selected", self._on_apply)
        self.min_rating.connect("changed", self._on_apply)
        self.inactive_days.connect("changed", self._on_apply)
        self.wtvector_row.connect("notify::active", self._on_apply)
        self.language_row.connect("notify::selected", self._on_apply)
        self.discord_names.connect("notify::active", self._on_apply)
        self.discord_daily.connect("notify::active", self._on_apply)
        self.discord_weekly.connect("notify::active", self._on_apply)
        self.background_row.connect("notify::active", self._on_background_toggled)
        self.autostart_row.connect("notify::active", self._on_apply)
        self.fetch_hours.connect("changed", self._on_apply)
        self.updates_row.connect("notify::active", self._on_apply)
        self.connect("close-request", self._on_close)

    def _on_background_toggled(self, *args):
        on = self.background_row.get_active()
        self.autostart_row.set_sensitive(on)
        if not on:
            self.autostart_row.set_active(False)  # nothing to start without it
        self._on_apply()

    def _on_close(self, *args):
        self._on_apply()
        tags = squadron_tags(self.app_window.cfg)
        tag = self.app_window.cfg["squadron_tag"]
        changed = ([value.casefold() for value in tags] !=
                   [value.casefold() for value in self.initial_tags] or
                   tag.casefold() != self.initial_tag.casefold())
        self.initial_tags = tags
        self.initial_tag = tag
        if changed:
            self.app_window.on_squadrons_changed()
        return False

    def _on_apply(self, *args):
        if self._updating_rows:
            return
        cfg = self.app_window.cfg
        before = (cfg.get("background"), cfg.get("autostart"), cfg.get("fetch_hours"))
        wtvector_before = bool(cfg.get("wtvector_enabled", False))
        tags = [part.strip() for part in self.tags_row.get_text().split(",")
                if part.strip()]
        selected = self.active_row.get_selected_item()
        selected_tag = selected.get_string() if selected else ""
        if selected_tag.casefold() not in {tag.casefold() for tag in tags}:
            selected_tag = cfg.get("squadron_tag", "") or ""
        set_squadron_tags(cfg, tags, selected_tag)
        tags = squadron_tags(cfg)
        cfg["min_rating"] = int(self.min_rating.get_value())
        cfg["inactive_days"] = int(self.inactive_days.get_value())
        cfg["wtvector_enabled"] = self.wtvector_row.get_active()
        cfg["discord_webhook"] = self.discord_row.get_text().strip()
        cfg["discord_names"] = self.discord_names.get_active()
        cfg["discord_weekly"] = self.discord_weekly.get_active()
        cfg["discord_daily"] = self.discord_daily.get_active()
        cfg["language"] = self.language_codes[self.language_row.get_selected()]
        cfg["check_updates"] = self.updates_row.get_active()
        cfg["background"] = self.background_row.get_active()
        cfg["autostart"] = self.autostart_row.get_active()
        cfg["fetch_hours"] = int(self.fetch_hours.get_value())
        save_config(cfg)
        self.app_window.refresh_squadron_picker()
        self._updating_rows = True
        self.active_row.set_model(Gtk.StringList.new(tags))
        active_index = next((i for i, tag in enumerate(tags)
                             if tag.casefold() == cfg["squadron_tag"].casefold()), 0)
        if tags:
            self.active_row.set_selected(active_index)
        self._updating_rows = False
        if before[1] != cfg["autostart"]:
            try:
                set_autostart(cfg["autostart"])
            except OSError as exc:
                self.app_window.show_toast(tr(
                    "Could not change the start at login setting: {error}", error=exc))
        if before[0] != cfg["background"] or before[2] != cfg["fetch_hours"]:
            self.app_window.apply_background()
        if wtvector_before != cfg["wtvector_enabled"]:
            self.app_window.render_wtvector()
            self.app_window.on_refresh()
            self.app_window.on_refresh_schedule()


class NoteDialog(Adw.Dialog):
    def __init__(self, app_window: "MainWindow", member: dict):
        super().__init__()
        self.app_window = app_window
        self.member = member
        self.tag = app_window.data["tag"]
        existing = app_window.notes.get(member["name"], {})
        self.set_title(tr("Recruitment notes"))
        self.set_follows_content_size(True)
        self.status_row = Adw.EntryRow(title=tr("Status"))
        self.status_row.set_text(existing.get("status", ""))
        self.note_row = Adw.EntryRow(title=tr("Private note"))
        self.note_row.set_text(existing.get("note", ""))
        group = Adw.PreferencesGroup()
        group.add(self.status_row)
        group.add(self.note_row)
        save = Gtk.Button(label=tr("Save note"))
        save.set_css_classes(["pill", "suggested-action"])
        save.set_halign(Gtk.Align.CENTER)
        save.connect("clicked", self._on_save)
        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=12,
            margin_top=18, margin_bottom=18, margin_start=18, margin_end=18,
        )
        box.append(group)
        box.append(save)
        self.set_child(box)

    def _on_save(self, *args):
        try:
            save_note(self.tag, self.member["name"], self.status_row.get_text(),
                      self.note_row.get_text())
        except (OSError, sqlite3.Error, ValueError) as exc:
            self.app_window.show_toast(str(exc))
            return
        self.app_window._reload_notes()
        self.app_window.render_members(self.app_window.search.get_text().lower())
        self.app_window.show_toast(tr("Note saved."))
        self.force_close()


# --------------------------------------------------------------------------- #
# Main window                                                                 #
# --------------------------------------------------------------------------- #

class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=APP_NAME)
        self.cfg = load_config()
        set_language(self.cfg["language"])  # before any widget text is built
        repair_autostart(self.cfg)
        migrate_notes()
        self.data = None
        self._data_by_tag = {}
        self.wtvector_client = WTVectorClient()
        self._wtvector_generation = {}
        self._wtvector_generation_lock = threading.Lock()
        self.notes = {}
        self.schedule = None
        self._failures = {}
        self._last_failure = {}
        self._updating_squadron_pick = False
        self.rank_filter: str | None = None   # active rank chip filter
        self.set_default_size(960, 720)
        keys = Gtk.EventControllerKey.new()
        keys.connect("key-pressed", self._on_key_pressed)
        self.add_controller(keys)

        css = Gtk.CssProvider()
        css.load_from_string(STYLE_CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        self.toast_overlay = Adw.ToastOverlay()
        self.banner = Adw.Banner(button_label=tr("Open settings"))
        self.banner.set_use_markup(False)
        self.banner.connect("button-clicked", lambda *_: self.open_settings())

        # its own banner: the other one is hidden after each fetch
        self.update_banner = Adw.Banner(button_label=tr("Download"))
        self.update_banner.connect("button-clicked", self._on_download_clicked)
        self.update_url = REPO_URL + "/releases"

        # season dates alert: stays while the squadron banner comes and goes
        self.season_banner = Adw.Banner()
        self.season_banner.set_use_markup(False)

        self.view_stack = Adw.ViewStack()
        switcher = Adw.ViewSwitcher(
            stack=self.view_stack, policy=Adw.ViewSwitcherPolicy.WIDE
        )

        header = Adw.HeaderBar(title_widget=switcher)
        btn_refresh = Gtk.Button(
            icon_name="view-refresh-symbolic", tooltip_text=tr("Refresh") + " (Ctrl+R)"
        )
        btn_refresh.connect("clicked", self.on_refresh)
        btn_export = Gtk.MenuButton(
            icon_name="document-save-symbolic", tooltip_text=tr("Export") + " (Ctrl+E)"
        )
        btn_export.set_popover(self._menu_popover([
            (tr("Members (CSV)"), self.on_export_csv),
            (tr("Inactive members (CSV)"), self.on_export_inactive),
            (tr("Season report (JSON)"), self.on_export_season_report),
            (tr("Season calendar (.ics)"), self.on_export_season_calendar),
            (tr("History backup (JSON)"), self.on_export_history),
        ]))
        btn_prefs = Gtk.MenuButton(icon_name="open-menu-symbolic")
        btn_prefs.set_tooltip_text(tr("Preferences…"))
        btn_prefs.set_popover(self._menu_popover([
            (tr("Import history"), self.on_import_history),
            (tr("Send stats to Discord"), self.on_send_discord),
            (tr("Preferences…"), self.open_settings),
            (tr("About WT-Platoon"), self.show_about),
        ]))

        # visible while something is being fetched
        self._busy = 0
        self.spinner = Gtk.Spinner(visible=False, tooltip_text=tr("Loading…"))

        for b in (btn_refresh, btn_export, btn_prefs, self.spinner):
            header.pack_end(b)

        self.squadron_pick = Gtk.DropDown.new_from_strings([])
        self.squadron_pick.set_tooltip_text(tr("Squadron tag"))
        self.squadron_pick.connect("notify::selected", self._on_squadron_picked)
        header.pack_start(self.squadron_pick)
        self.refresh_squadron_picker()

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(header)

        self.search = Gtk.SearchEntry(placeholder_text=tr("Filter members…"))
        self.search.set_tooltip_text(tr("Filter members…"))
        self.search.connect("search-changed", self.on_search_changed)

        # rank colour legend (clickable: filters the member list by rank)
        rank_legend = self.build_rank_legend()

        self.members_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.members_list.set_css_classes(["boxed-list"])

        members_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        members_inner.append(self.search)

        sort_box = Gtk.Box(spacing=6)
        sort_box.append(Gtk.Label(label=tr("Sort by")))
        sort_ids = list(SORT_OPTIONS)
        sort_pick = Gtk.DropDown.new_from_strings(
            [tr(SORT_OPTIONS[i][0]) for i in sort_ids])
        if self.cfg["sort_by"] in sort_ids:
            sort_pick.set_selected(sort_ids.index(self.cfg["sort_by"]))
        sort_box.append(sort_pick)
        sort_reverse = Gtk.ToggleButton(
            icon_name="view-sort-descending-symbolic",
            tooltip_text=tr("Reverse order"),
            active=bool(self.cfg["sort_reverse"]),
        )
        sort_box.append(sort_reverse)
        self.only_inactive = False
        self.inactive_toggle = Gtk.ToggleButton(
            label=tr("Inactive for {days}+ days", days=int(self.cfg["inactive_days"])),
            tooltip_text=tr("Only members at zero activity for several recorded days"),
        )
        self.inactive_toggle.connect("toggled", self.on_inactive_toggled)
        sort_box.append(self.inactive_toggle)

        def on_sort_changed(*_):
            self.cfg["sort_by"] = sort_ids[sort_pick.get_selected()]
            self.cfg["sort_reverse"] = sort_reverse.get_active()
            save_config(self.cfg)
            if self.data:
                self.render_members(self.search.get_text().lower())

        sort_pick.connect("notify::selected", on_sort_changed)
        sort_reverse.connect("toggled", on_sort_changed)
        members_inner.append(sort_box)
        members_inner.append(rank_legend)
        members_inner.append(self.members_list)
        members_clamp = Adw.Clamp(child=members_inner, tightening_threshold=640)
        members_page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_top=12, margin_bottom=24, margin_start=12, margin_end=12,
        )
        members_page.append(members_clamp)
        members_scroll = Gtk.ScrolledWindow(child=members_page, vexpand=True)

        # --- overview page -------------------------------------------------- #
        self.overview_title = Gtk.Label(xalign=0.0)
        self.overview_title.set_css_classes(["title-2"])
        self.overview_title.set_wrap(True)
        self.overview_title.set_xalign(0)
        self.overview_date = Gtk.Label(xalign=0.0)
        self.overview_date.set_css_classes(["dim-label", "caption"])
        self.overview_date.set_xalign(0)
        self.overview_change = Gtk.Label(xalign=0.0, wrap=True)
        self.overview_change.set_visible(False)

        self.description_label = Gtk.Label(xalign=0.0)
        self.description_label.set_wrap(True)
        self.description_label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.description_label.set_xalign(0)
        self.description_label.set_css_classes(["body"])
        self.description_card = Adw.Bin(child=self.description_label)
        self.description_card.set_css_classes(["card", "description-card"])
        self.description_card.set_visible(False)  # shown only if a description exists

        self.stats_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=12, homogeneous=True
        )

        self.histogram = Gtk.DrawingArea()
        self.histogram.set_content_height(260)
        self.histogram.set_draw_func(self.draw_histogram)
        hist_card = Adw.Bin(child=self.histogram)
        hist_card.set_css_classes(["card"])
        hist_card.set_margin_top(4)

        overview_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        overview_inner.append(self.overview_title)
        overview_inner.append(self.overview_date)
        overview_inner.append(self.overview_change)
        overview_inner.append(self.stats_box)
        overview_inner.append(self.description_card)
        overview_inner.append(hist_card)
        overview_clamp = Adw.Clamp(child=overview_inner, tightening_threshold=640)
        overview_page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_top=18, margin_bottom=24, margin_start=12, margin_end=12,
        )
        overview_page.append(overview_clamp)
        overview_scroll = Gtk.ScrolledWindow(child=overview_page, vexpand=True)

        # --- SRE page (SQB season schedule) ---------------------------------- #
        self.sre_title = Gtk.Label(label=tr("Loading…"), xalign=0.0)
        self.sre_title.set_css_classes(["title-2"])
        self.sre_title.set_wrap(True)
        self.sre_title.set_xalign(0)
        self.sre_updated = Gtk.Label(xalign=0.0)
        self.sre_updated.set_css_classes(["dim-label", "caption"])
        self.sre_updated.set_xalign(0)
        self.sre_sessions = Gtk.Label(xalign=0.0, wrap=True)
        self.sre_sessions.set_css_classes(["dim-label", "caption"])
        self.sre_sessions.set_visible(False)

        self.sre_stats_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=12, homogeneous=True
        )

        self.sre_progress = Gtk.LevelBar(min_value=0.0, max_value=1.0, value=0.0)
        self.sre_progress.set_mode(Gtk.LevelBarMode.CONTINUOUS)
        self.sre_progress.set_css_classes(["season"])
        self.sre_progress.set_valign(Gtk.Align.CENTER)
        self.sre_progress_label = Gtk.Label(xalign=0.0)
        self.sre_progress_label.set_css_classes(["caption", "dim-label"])
        self.sre_progress_label.set_xalign(0)

        progress_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        progress_box.set_css_classes(["card", "description-card"])
        progress_box.append(self.sre_progress_label)
        progress_box.append(self.sre_progress)

        self.sre_weeks_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.sre_weeks_list.set_css_classes(["boxed-list"])

        # ranking by personal clan rating, filled once the squadron is loaded
        self.sre_ranking_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=8, visible=False)
        ranking_heading = Gtk.Label(label=tr("SRE ranking (clan rating)"), xalign=0.0)
        ranking_heading.set_css_classes(["heading"])
        self.sre_ranking_note = Gtk.Label(xalign=0.0, wrap=True)
        self.sre_ranking_note.set_css_classes(["dim-label", "caption"])
        self.sre_ranking_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.sre_ranking_list.set_css_classes(["boxed-list"])
        self.sre_ranking_box.append(ranking_heading)
        self.sre_ranking_box.append(self.sre_ranking_note)
        self.sre_ranking_box.append(self.sre_ranking_list)

        sre_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        sre_inner.append(self.sre_title)
        sre_inner.append(self.sre_updated)
        sre_inner.append(self.sre_sessions)
        sre_inner.append(self.sre_stats_box)
        sre_inner.append(progress_box)
        sre_inner.append(self.sre_ranking_box)
        sre_inner.append(self.sre_weeks_list)
        sre_clamp = Adw.Clamp(child=sre_inner, tightening_threshold=640)
        sre_page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_top=18, margin_bottom=24, margin_start=12, margin_end=12,
        )
        sre_page.append(sre_clamp)
        sre_scroll = Gtk.ScrolledWindow(child=sre_page, vexpand=True)

        # --- history page ---------------------------------------------------- #
        self.history = []
        self.history_error = ""
        history_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

        def heading(text):
            label = Gtk.Label(label=text, xalign=0.0)
            label.set_css_classes(["heading"])
            history_inner.append(label)

        def chart(points_getter):
            area = Gtk.DrawingArea()
            area.set_content_height(180)
            area.set_draw_func(
                lambda _a, cr, w, h: draw_line_chart(cr, w, h, points_getter())
            )
            card = Adw.Bin(child=area)
            card.set_css_classes(["card"])
            history_inner.append(card)
            return area

        self.history_note = Gtk.Label(xalign=0.0, wrap=True)
        self.history_note.set_css_classes(["dim-label", "caption"])
        history_inner.append(self.history_note)
        heading(tr("Arrivals and departures"))
        self.changes_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.changes_list.set_css_classes(["boxed-list"])
        history_inner.append(self.changes_list)
        heading(tr("Average activity (members with activity)"))
        self.avg_chart = chart(lambda: [
            (d, average_activity(m)) for d, m in self.history])
        heading(tr("Members with activity"))
        self.active_chart = chart(lambda: [
            (d, active_count(m)) for d, m in self.history])
        heading(tr("Members"))
        self.count_chart = chart(lambda: [
            (d, len(m)) for d, m in self.history])
        heading(tr("Activity of one member"))
        self.member_pick = Gtk.DropDown.new_from_strings([])
        self.member_pick.set_expression(
            Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        self.member_pick.set_enable_search(True)
        history_inner.append(self.member_pick)
        self.member_chart = chart(self._member_points)
        self.member_pick.connect(
            "notify::selected", lambda *_: self.member_chart.queue_draw())
        # personal rating only counts during SRE: shown once ratings exist
        self.rating_heading = Gtk.Label(
            label=tr("Average SRE rating (current season)"), xalign=0.0)
        self.rating_heading.set_css_classes(["heading"])
        history_inner.append(self.rating_heading)
        self.rating_chart = chart(lambda: [
            (d, average_rating(m)) for d, m in self._season_history()])
        self.rating_card = self.rating_chart.get_parent()

        history_page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_top=18, margin_bottom=24, margin_start=12, margin_end=12,
        )
        history_page.append(
            Adw.Clamp(child=history_inner, tightening_threshold=640))
        history_scroll = Gtk.ScrolledWindow(child=history_page, vexpand=True)

        self.wtv_title = Gtk.Label(xalign=0.0)
        self.wtv_title.set_css_classes(["title-2"])
        self.wtv_status = Gtk.Label(xalign=0.0, wrap=True)
        self.wtv_status.set_css_classes(["dim-label", "caption"])
        self.wtv_stats_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=12, homogeneous=True)
        self.wtv_clans_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.wtv_clans_list.set_css_classes(["boxed-list"])
        self.wtv_records_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.wtv_records_list.set_css_classes(["boxed-list"])
        wtv_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        wtv_inner.append(self.wtv_title)
        wtv_inner.append(self.wtv_status)
        wtv_inner.append(self.wtv_stats_box)
        clans_heading = Gtk.Label(label=tr("Clan leaderboard"), xalign=0.0)
        clans_heading.set_css_classes(["heading"])
        wtv_inner.append(clans_heading)
        wtv_inner.append(self.wtv_clans_list)
        records_heading = Gtk.Label(label=tr("Records"), xalign=0.0)
        records_heading.set_css_classes(["heading"])
        wtv_inner.append(records_heading)
        wtv_inner.append(self.wtv_records_list)
        wtv_clamp = Adw.Clamp(child=wtv_inner, tightening_threshold=640)
        wtv_page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_top=18, margin_bottom=24, margin_start=12, margin_end=12,
        )
        wtv_page.append(wtv_clamp)
        wtv_scroll = Gtk.ScrolledWindow(child=wtv_page, vexpand=True)

        self.view_stack.add_titled_with_icon(
            members_scroll, "members", tr("Members"),
            icon_name="system-users-symbolic",
        )
        self.view_stack.add_titled_with_icon(
            overview_scroll, "overview", tr("Overview"),
            icon_name="chart-bar-symbolic",
        )
        self.view_stack.add_titled_with_icon(
            sre_scroll, "sre", tr("SRE"),
            icon_name="x-office-calendar-symbolic",
        )

        self.view_stack.add_titled_with_icon(
            history_scroll, "history", tr("History"),
            icon_name="document-open-recent-symbolic",
        )
        self.view_stack.add_titled_with_icon(
            wtv_scroll, "wtvector", "WTVector",
            icon_name="network-server-symbolic",
        )

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.append(self.update_banner)
        content.append(self.season_banner)
        content.append(self.banner)
        content.append(self.view_stack)
        toolbar.set_content(content)
        self.toast_overlay.set_child(toolbar)
        self.set_content(self.toast_overlay)

        self.tray = None
        self._held = False
        self._timer = 0
        self.connect("close-request", self._on_close_request)
        self.apply_background()
        self.render_wtvector()

        # startup behaviour:
        #  - season schedule fetched unconditionally
        #  - tag configured -> auto-fetch the squadron list, else welcome dialog
        GLib.idle_add(self.on_refresh_schedule)
        if self.cfg.get("check_updates", True):
            threading.Thread(target=self._update_worker, daemon=True).start()
        if squadron_tags(self.cfg):
            GLib.idle_add(self.on_refresh)
        else:
            GLib.idle_add(self.show_welcome)

    # ---- widgets ----------------------------------------------------------- #

    @staticmethod
    def build_rank_dot(rank: str) -> Gtk.Widget:
        """Small coloured dot used in member rows and the legend."""
        dot = Gtk.Box()
        dot.set_size_request(13, 13)
        dot.set_valign(Gtk.Align.CENTER)
        dot.add_css_class("rank-badge")
        dot.add_css_class(f"rank-{rank}")
        return dot

    def build_rank_legend(self) -> Gtk.Widget:
        """Clickable legend: one chip per rank; click filters the list."""
        flow = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            homogeneous=True, column_spacing=6, row_spacing=6,
            max_children_per_line=5, min_children_per_line=2,
        )
        self.legend_flow = flow
        return flow

    def refresh_rank_legend(self):
        """(Re)build the legend chips with current member counts and the
        active-filter highlight."""
        child = self.legend_flow.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.legend_flow.remove(child)
            child = nxt

        counts = {rank: 0 for rank in RANKS}
        if self.data:
            for m in self.data["members"]:
                if m["rank"] in counts:
                    counts[m["rank"]] += 1

        for rank in RANKS:
            chip = Gtk.Button()
            chip.set_has_frame(False)
            chip.set_css_classes(["rank-legend-chip"])
            chip.set_tooltip_text(
                tr("Filter by {rank}", rank=rank_label(rank))
                if self.rank_filter != rank
                else tr("Clear rank filter")
            )
            inner = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL, spacing=6,
                valign=Gtk.Align.CENTER,
            )
            inner.append(self.build_rank_dot(rank))
            label = Gtk.Label(
                label=f"{rank_label(rank)} ({counts[rank]})"
                if self.data
                else rank_label(rank)
            )
            inner.append(label)
            chip.set_child(inner)
            if self.rank_filter == rank:
                chip.add_css_class("chip-active")
            chip.connect("clicked", self._on_chip_clicked, rank)
            self.legend_flow.insert(chip, -1)

    def _on_chip_clicked(self, _btn: Gtk.Button, rank: str):
        """Toggle a single-rank filter; clicking the active chip clears it."""
        self.rank_filter = None if self.rank_filter == rank else rank
        self.refresh_rank_legend()
        self.render_members(self.search.get_text().lower())

    # ---- actions ---------------------------------------------------------- #

    def _menu_popover(self, entries: list) -> "Gtk.Popover":
        """A popover with one button per (label, action)."""
        popover = Gtk.Popover()
        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, margin_top=6,
            margin_bottom=6, margin_start=6, margin_end=6,
        )
        for label, action in entries:
            button = Gtk.Button(label=label)
            button.connect("clicked", lambda _, run=action: (popover.popdown(), run()))
            box.append(button)
        popover.set_child(box)
        return popover

    def _set_busy(self, step: int):
        """Count the fetches in progress (main thread only)."""
        self._busy = max(self._busy + step, 0)
        self.spinner.set_visible(self._busy > 0)
        self.spinner.set_spinning(self._busy > 0)
        return False

    def _on_key_pressed(self, _controller, keyval, _keycode, state):
        action = keyboard_action(keyval, state)
        if action == "refresh":
            self.on_refresh()
            return True
        if action == "export":
            self.on_export_csv()
            return True
        return False

    def refresh_squadron_picker(self):
        tags = squadron_tags(self.cfg)
        self._updating_squadron_pick = True
        self.squadron_pick.set_model(Gtk.StringList.new(tags))
        active = self.cfg.get("squadron_tag", "") or ""
        selected = next((i for i, tag in enumerate(tags)
                         if tag.casefold() == active.casefold()), 0)
        if tags:
            self.squadron_pick.set_selected(selected)
        self.squadron_pick.set_visible(bool(tags))
        self._updating_squadron_pick = False

    def _on_squadron_picked(self, *args):
        if self._updating_squadron_pick:
            return
        tags = squadron_tags(self.cfg)
        selected = self.squadron_pick.get_selected()
        if not 0 <= selected < len(tags):
            return
        tag = tags[selected]
        if tag.casefold() == (self.cfg.get("squadron_tag") or "").casefold():
            return
        self.cfg["squadron_tag"] = tag
        save_config(self.cfg)
        self.on_tag_changed()

    def on_squadrons_changed(self):
        self.refresh_squadron_picker()
        self.on_tag_changed()

    def on_edit_note(self, _button, member):
        NoteDialog(self, member).present(self)

    def show_welcome(self):
        WelcomeDialog(self).present(self)
        return GLib.SOURCE_REMOVE

    def show_about(self):
        """About dialog: version, licence, links, data locations, versions."""
        adw_version = f"{Adw.get_major_version()}.{Adw.get_minor_version()}.{Adw.get_micro_version()}"
        gtk_version = f"{Gtk.get_major_version()}.{Gtk.get_minor_version()}.{Gtk.get_micro_version()}"
        debug_info = "\n".join([
            f"WT-Platoon {__version__}",
            f"Python {sys.version.split()[0]}",
            f"GTK {gtk_version}",
            f"libadwaita {adw_version}",
            f"Configuration: {CONFIG_FILE}",
            f"History: {HISTORY_DB}",
        ])
        comments = "\n\n".join([
            tr("War Thunder squadron manager"),
            tr("Squadron data comes from the public pages of warthunder.com. "
               "Everything is stored on your computer."),
            tr("Unofficial tool, not affiliated with Gaijin Entertainment. "
               "War Thunder is a trademark of Gaijin Entertainment."),
        ])
        kwargs = dict(
            application_name="WT-Platoon",
            application_icon=APP_ID,
            version=__version__,
            developer_name="pixtolero",
            developers=["pixtolero https://github.com/pixtolero"],
            copyright="© 2026 pixtolero",
            license_type=Gtk.License.MIT_X11,
            website="https://github.com/pixtolero/wt-platoon",
            issue_url="https://github.com/pixtolero/wt-platoon/issues",
            comments=comments,
            debug_info=debug_info,
            debug_info_filename="wt-platoon-debug.txt",
        )
        if hasattr(Adw, "AboutDialog"):  # libadwaita >= 1.5
            Adw.AboutDialog(**kwargs).present(self)
        else:
            Adw.AboutWindow(transient_for=self, modal=True, **kwargs).present()

    def open_settings(self, *args):
        SettingsDialog(self).present()

    # ---- background mode ---------------------------------------------------- #

    def can_start_hidden(self) -> bool:
        return bool(self.cfg.get("background") and squadron_tags(self.cfg))

    def apply_background(self):
        """Tray icon, periodic fetch and "keep running" follow the settings."""
        on = bool(self.cfg.get("background"))
        app = self.get_application()
        if on and not self._held:
            app.hold()
            self._held = True
        elif not on and self._held:
            app.release()
            self._held = False
        if on and self.tray is None:
            self.tray = Tray(
                APP_NAME, TRAY_ICON, tray_icon_theme_path(), self.present,
                [(tr("Show WT-Platoon"), self.present),
                 (tr("Refresh now"), lambda: self.on_refresh()),
                 (tr("Quit"), app.quit)])
            self.tray.start()
        elif not on and self.tray is not None:
            self.tray.stop()
            self.tray = None
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        if on:
            self._timer = GLib.timeout_add_seconds(BACKGROUND_TICK, self._on_tick)

    def _on_close_request(self, *_args):
        if self.cfg.get("background"):
            self.set_visible(False)  # keep running in the tray
            return True
        return False

    def _on_tick(self):
        hours = float(self.cfg.get("fetch_hours", 6))
        now = dt.datetime.now(dt.timezone.utc)
        started = False
        for tag in squadron_tags(self.cfg):
            key = tag.lower()
            data = self._data_by_tag.get(key) or cached_squadron(tag)
            if data:
                self._data_by_tag[key] = data
            if (due_for_fetch(data, hours, now)
                    and retry_allowed(self._failures.get(key, 0),
                                      self._last_failure.get(key), hours, now)):
                started = True
                threading.Thread(target=self._fetch_worker, args=(tag, True),
                                 daemon=True).start()
        if started:
            self.on_refresh_schedule()
        return GLib.SOURCE_CONTINUE

    def _is_current(self, tag: str) -> bool:
        return tag.lower() == (self.cfg.get("squadron_tag") or "").lower()

    def on_tag_changed(self):
        key = (self.cfg.get("squadron_tag") or "").lower()
        self._failures.pop(key, None)
        self._last_failure.pop(key, None)
        self.data = self._data_by_tag.get(key)
        self._reload_notes()
        self._reload_history()
        self.refresh_squadron_picker()
        if self.data:
            self.refresh_rank_legend()
            self.render_members(self.search.get_text().lower())
            self.render_overview()
            self.render_wtvector()
            self.render_sre_ranking()
            self.render_history()
        else:
            self.render_members("")
            self.render_wtvector()
            self.history_note.set_text("")
        if self.cfg["squadron_tag"]:
            self.on_refresh()
        else:
            self.show_welcome()

    def on_refresh(self, *args):
        tags = squadron_tags(self.cfg)
        if not tags:
            self.show_welcome()
            return GLib.SOURCE_REMOVE
        active = self.cfg["squadron_tag"]
        self.banner.set_title(tr("Fetching squadron '{tag}'…", tag=active))
        self.banner.set_revealed(True)
        for tag in tags:
            background = tag.casefold() != active.casefold()
            threading.Thread(target=self._fetch_worker, args=(tag, background),
                             daemon=True).start()
        return GLib.SOURCE_REMOVE

    def on_refresh_schedule(self, *args):
        threading.Thread(
            target=self._fetch_schedule_worker, daemon=True
        ).start()
        return GLib.SOURCE_REMOVE

    def _fetch_worker(self, tag: str, background: bool = False):
        GLib.idle_add(self._set_busy, 1)
        try:
            self._fetch_and_report(tag, background)
        finally:
            GLib.idle_add(self._set_busy, -1)

    def _fetch_and_report(self, tag: str, background: bool):
        key = tag.lower()
        with self._wtvector_generation_lock:
            generation = self._wtvector_generation.get(key, 0) + 1
            self._wtvector_generation[key] = generation
        try:
            data = cached_squadron(tag)
            fresh = data is None
            if fresh:
                data = fetch_squadron(tag)
                store_squadron(data)
        except Exception as exc:
            GLib.idle_add(self._on_error, str(exc), tag)
            return
        # members first: WTVector can be slow and must not hold them back
        GLib.idle_add(self._on_data, data, fresh, background)
        if self.cfg.get("wtvector_enabled"):
            enriched = enrich_with_wtvector(data, self.cfg, self.wtvector_client)
            GLib.idle_add(self._on_wtvector, enriched, generation)

    def _summary_worker(self, data: dict, history: list):
        # waits here, off the interface: the summary includes the clan figures
        data = enrich_with_wtvector(data, self.cfg, self.wtvector_client)
        for send, message in (
            (send_daily_if_due, tr("Daily summary sent to Discord.")),
            (send_weekly_if_due, tr("Weekly summary sent to Discord.")),
        ):
            try:
                if send(self.cfg, data, history):
                    GLib.idle_add(self.show_toast, f"{message} ({data['tag']})")
            except ValueError as exc:
                GLib.idle_add(self.show_toast, str(exc))

    def _update_worker(self):
        version = check_for_update()
        if version:
            GLib.idle_add(self._on_update, version)

    def _on_update(self, version: str):
        self.update_url = f"{REPO_URL}/releases/tag/v{version}"
        self.update_banner.set_title(tr("Version {version} is available.", version=version))
        self.update_banner.set_revealed(True)
        return GLib.SOURCE_REMOVE

    def _on_download_clicked(self, *_args):
        Gtk.UriLauncher.new(self.update_url).launch(self, None, None)

    def _fetch_schedule_worker(self):
        GLib.idle_add(self._set_busy, 1)
        try:
            sched = fetch_season_schedule(
                use_wtvector=self.cfg.get("wtvector_enabled", False),
                client=self.wtvector_client,
            )
            GLib.idle_add(self._on_schedule, sched)
        except Exception as exc:
            GLib.idle_add(self._on_schedule_error, str(exc))
        finally:
            GLib.idle_add(self._set_busy, -1)

    def _record_background_data(self, data: dict):
        try:
            if not save_snapshot(data):
                return
            history = load_history(data["tag"])
        except (OSError, sqlite3.Error) as exc:
            print(f"Could not save history: {exc}")
            return
        if self.cfg.get("discord_daily") or self.cfg.get("discord_weekly"):
            threading.Thread(target=self._summary_worker,
                             args=(data, history), daemon=True).start()

    def _on_data(self, data: dict, fresh: bool = True, background: bool = False):
        configured = {tag.casefold() for tag in squadron_tags(self.cfg)}
        if data["tag"].casefold() not in configured:
            return GLib.SOURCE_REMOVE
        key = data["tag"].lower()
        previous = self._data_by_tag.get(key) or {}
        if self.cfg.get("wtvector_enabled") and "wtvector" in previous:
            # keep the figures on screen until the new ones arrive
            data = {**data, "wtvector": previous["wtvector"]}
        self._data_by_tag[key] = data
        if not self._is_current(data["tag"]):
            if fresh:
                self._record_background_data(data)
            return GLib.SOURCE_REMOVE
        self._failures[key] = 0
        self._last_failure.pop(key, None)
        self.banner.set_revealed(False)
        self.data = data
        self._reload_notes()
        note = ""
        try:
            if fresh and not save_snapshot(data):
                note = " " + tr("Incomplete list: not saved to history.")
        except (OSError, sqlite3.Error) as exc:
            print(f"Could not save history: {exc}")
            note = " " + tr("Could not save history.")
        self._reload_history()
        if fresh and (self.cfg.get("discord_daily") or self.cfg.get("discord_weekly")):
            threading.Thread(target=self._summary_worker,
                             args=(data, list(self.history)), daemon=True).start()
        self.refresh_rank_legend()
        self.render_members(self.search.get_text().lower())
        self.render_overview()
        self.render_wtvector()
        self.render_sre_ranking()
        self.render_history()
        if background:
            return GLib.SOURCE_REMOVE
        self.view_stack.set_visible_child_name("members")
        if fresh:
            self.show_toast(
                tr("Loaded {count} members.", count=len(data["members"])) + note)
        else:
            age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(
                data["fetched_at"])
            self.show_toast(tr("Already up to date (updated {minutes} min ago).",
                               minutes=int(age.total_seconds() // 60)))
        return GLib.SOURCE_REMOVE

    def _on_wtvector(self, enriched: dict, generation: int | None = None):
        key = enriched["tag"].lower()
        if generation is not None:
            with self._wtvector_generation_lock:
                current = self._wtvector_generation.get(key)
            if generation != current:
                return GLib.SOURCE_REMOVE
        data = self._data_by_tag.get(key)
        if data is None or "wtvector" not in enriched:
            return GLib.SOURCE_REMOVE
        data = {**data, "wtvector": enriched["wtvector"]}
        self._data_by_tag[key] = data
        if self._is_current(data["tag"]):
            self.data = data
            self.render_wtvector()
        return GLib.SOURCE_REMOVE

    def _on_error(self, message: str, tag: str):
        key = tag.lower()
        self._failures[key] = self._failures.get(key, 0) + 1
        self._last_failure[key] = dt.datetime.now(dt.timezone.utc)
        if not self._is_current(tag):
            return GLib.SOURCE_REMOVE
        self.banner.set_title(message[:150])
        self.banner.set_revealed(True)
        return GLib.SOURCE_REMOVE

    def _on_schedule(self, sched: dict):
        self.schedule = sched
        alert = season_alert(sched)
        self.season_banner.set_title(alert or "")
        self.season_banner.set_revealed(alert is not None)
        self.render_schedule()
        self.render_history()  # curves are limited to the current season
        return GLib.SOURCE_REMOVE

    def _on_schedule_error(self, message: str):
        self.season_banner.set_title(message)
        self.season_banner.set_revealed(True)
        self.sre_title.set_text(tr("SRE — season schedule unavailable"))
        self.sre_updated.set_text(message[:200])
        child = self.sre_weeks_list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.sre_weeks_list.remove(child)
            child = nxt
        err = Adw.ActionRow(use_markup=False,
                            title=tr("Could not load the season schedule"),
                            subtitle=message[:120])
        self.sre_weeks_list.append(err)
        return GLib.SOURCE_REMOVE

    def on_search_changed(self, entry):
        if self.data:
            self.render_members(entry.get_text().lower())

    def on_send_discord(self):
        webhook = self.cfg.get("discord_webhook", "")
        if not webhook:
            self.show_toast(tr("Add a Discord webhook URL in Preferences first."))
            return
        if not self.data:
            self.show_toast(tr("Nothing to send yet."))
            return
        threading.Thread(
            target=self._discord_worker,
            args=(webhook, self.data, list(self.history), bool(self.cfg.get("discord_names"))),
            daemon=True,
        ).start()

    def _discord_worker(self, webhook: str, data: dict, history: list, names: bool):
        try:
            send_discord(webhook, data, history, names)
            message = tr("Stats sent to Discord.")
        except ValueError as exc:
            message = str(exc)
        # returns None, so idle_add runs it only once
        GLib.idle_add(self.show_toast, message)

    def on_inactive_toggled(self, button):
        self.only_inactive = button.get_active()
        if self.data:
            self.render_members(self.search.get_text().lower())

    def filtered_members(self, needle: str) -> list:
        """Members matching the search box and the rank filter (unsorted)."""
        members = self.data["members"] if self.data else []
        rows = [m for m in members if needle in m["name"].lower()]
        if self.rank_filter:
            rows = [m for m in rows if m["rank"] == self.rank_filter]
        return rows

    def on_export_inactive(self, *args):
        if not self.data:
            self.show_toast(tr("Nothing to export yet."))
            return
        report = inactivity_report(
            self.filtered_members(self.search.get_text().lower()),
            self.history, int(self.cfg["inactive_days"]))
        if not report:
            self.show_toast(tr("No inactive member to export."))
            return
        try:
            directory = export_dir()
            directory.mkdir(parents=True, exist_ok=True)
            out = directory / (
                f"squadron_{self.data['tag']}_inactive_{dt.date.today():%Y%m%d}.csv")
            with out.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["name", "rank", "joined", "days_inactive",
                                 "inactive_since", "last_active",
                                 "last_activity_points"])
                for r in report:
                    writer.writerow([
                        csv_safe(r["name"]), r["rank"], iso_date(r["joined"]),
                        r["days"], r["since"].isoformat(),
                        r["last_active"].isoformat() if r["last_active"] else "",
                        r["last_points"] if r["last_points"] is not None else "",
                    ])
        except OSError as exc:
            self.show_toast(tr("Could not export CSV: {error}", error=exc))
            return
        self.show_toast(tr("CSV exported: {path}", path=out))

    def on_export_csv(self, *args):
        if not self.data:
            self.show_toast(tr("Nothing to export yet."))
            return
        try:
            directory = export_dir()
            directory.mkdir(parents=True, exist_ok=True)
            out = directory / (
                f"squadron_{self.data['tag']}_{dt.date.today():%Y%m%d}.csv"
            )
            with out.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(
                    ["name", "rank", "personal_rating", "activity", "joined"]
                )
                for m in self.data["members"]:
                    writer.writerow([
                        csv_safe(m["name"]), m["rank"],
                        m["personal_rating"], m["activity"], m["joined"],
                    ])
        except OSError as exc:
            self.show_toast(tr("Could not export CSV: {error}", error=exc))
            return
        self.show_toast(tr("CSV exported: {path}", path=out))

    def on_export_season_calendar(self, *args):
        if not self.schedule:
            self.show_toast(tr("Nothing to export yet."))
            return
        dialog = Gtk.FileDialog()
        dialog.set_title(tr("Export season calendar"))
        dialog.set_initial_name(f"wt-platoon-season-{self.schedule['season_start']}.ics")
        dialog.save(self, None, self._on_season_calendar_dialog)

    def _on_season_calendar_dialog(self, dialog, result):
        try:
            file = dialog.save_finish(result)
            destination = file.get_path() if file else None
            if not destination:
                return
            out = export_season_calendar(Path(destination), self.schedule)
            self.show_toast(tr("Season calendar exported: {path}", path=out))
        except (GLib.Error, OSError, ValueError, sqlite3.Error) as exc:
            self.show_toast(tr("Could not export season calendar: {error}", error=exc))

    def on_export_season_report(self, *args):
        if not self.data or not self.schedule:
            self.show_toast(tr("Nothing to export yet."))
            return
        dialog = Gtk.FileDialog()
        dialog.set_title(tr("Export season report"))
        dialog.set_initial_name(
            f"wt-platoon-season-{self.data['tag']}-{self.schedule['season_start']}.json"
        )
        dialog.save(self, None, self._on_season_report_dialog)

    def _on_season_report_dialog(self, dialog, result):
        try:
            file = dialog.save_finish(result)
            destination = file.get_path() if file else None
            if not destination:
                return
            out = export_season_report(
                Path(destination), self.data, self.history, self.schedule
            )
            self.show_toast(tr("Season report exported: {path}", path=out))
        except (GLib.Error, OSError, ValueError, sqlite3.Error) as exc:
            self.show_toast(tr("Could not export season report: {error}", error=exc))

    def on_export_history(self, *args):
        dialog = Gtk.FileDialog()
        dialog.set_title(tr("Export history"))
        dialog.set_initial_name(f"wt-platoon-history-{dt.date.today():%Y-%m-%d}.json")
        dialog.save(self, None, self._on_history_export_dialog)

    def _on_history_export_dialog(self, dialog, result):
        try:
            file = dialog.save_finish(result)
            destination = file.get_path() if file else None
            if not destination:
                return
            out = export_history(Path(destination))
            self.show_toast(tr("History exported: {path}", path=out))
        except (GLib.Error, OSError, ValueError, sqlite3.Error) as exc:
            self.show_toast(tr("Could not export history: {error}", error=exc))

    def on_import_history(self, *args):
        dialog = Gtk.FileDialog()
        dialog.set_title(tr("Import history"))
        dialog.open(self, None, self._on_history_import_dialog)

    def _on_history_import_dialog(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            source = file.get_path() if file else None
            if not source:
                return
            count = import_history(Path(source))
            self._reload_history()
            if self.data:
                self.render_members(self.search.get_text().lower())
                self.render_overview()
                self.render_history()
            self.show_toast(tr("History imported: {count}", count=count))
        except (GLib.Error, OSError, ValueError, sqlite3.Error) as exc:
            self.show_toast(tr("Could not import history: {error}", error=exc))

    # ---- rendering -------------------------------------------------------- #

    def render_members(self, needle: str):
        child = self.members_list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.members_list.remove(child)
            child = nxt

        members = self.data["members"] if self.data else []
        low = int(self.cfg["min_rating"])
        rows = self.filtered_members(needle)
        limit = int(self.cfg["inactive_days"])
        self.inactive_toggle.set_label(tr("Inactive for {days}+ days", days=limit))
        long_names = {r["name"] for r in inactivity_report(rows, self.history, limit)}
        if self.only_inactive:
            rows = [m for m in rows if m["name"] in long_names]
        rows = sort_members(rows, self.cfg["sort_by"], self.cfg["sort_reverse"])
        sre_active = any(m["personal_rating"] for m in members)
        flagged_count = sum(1 for m in rows if (m["personal_rating"] or 0) <= low)

        inactive_count = sum(1 for m in rows if m["activity"] == 0)
        since = inactive_since(self.history)
        long_count = sum(1 for m in rows if m["name"] in long_names)
        parts = [tr("{count} shown", count=len(rows))]
        if self.only_inactive:
            parts.append(tr("Inactive for {days}+ days", days=limit))
        if self.rank_filter:
            parts.append(tr("rank: {rank}", rank=rank_label(self.rank_filter)))
        if sre_active:
            parts.append(tr("{count} at or below rating {rating}",
                            count=flagged_count, rating=low))
        no_activity = tr("{count} with no activity", count=inactive_count)
        if inactive_count:
            no_activity += " (" + tr("{count} for {days}+ days",
                                     count=long_count, days=limit) + ")"
        parts.append(no_activity)
        header = Adw.ActionRow(title=" · ".join(parts))
        self.members_list.append(header)

        for m in rows:
            start = since.get(m["name"])
            self.members_list.append(self.build_member_row(
                m, low, sre_active, start,
                recorded_days(self.history, start) if start else 0))


    def build_member_row(
        self, m: dict, low: int, sre_active: bool = False,
        zero_since: dt.date | None = None, zero_days: int = 0,
    ) -> Adw.ActionRow:
        rating = m["personal_rating"]
        row = Adw.ActionRow(title=m["name"])
        row.set_use_markup(False)

        # rank color dot
        row.add_prefix(self.build_rank_dot(m["rank"]))
        row.get_last_child().set_tooltip_text(rank_label(m["rank"]))  # last prefix = dot

        # subtitle
        activity = m["activity"]
        bits = [rank_label(m["rank"]), tr("joined {date}", date=m["joined"])]
        # the personal rating only counts during SRE: hide it while it is 0
        if rating:
            bits.append(tr("SRE rating {rating}", rating=f"{rating:,}"))
        alert = ""
        if activity == 0:
            alert = "\n" + tr("⚠ No activity")
            if zero_since and zero_days > 1:
                alert += " · " + tr(
                    "recorded since {date} ({days} days)",
                    date=fmt_day_month_abbr(zero_since),
                    days=zero_days,
                )
        row.set_subtitle(" · ".join(bits) + alert)

        # right side: rating value + progress bar
        vbox = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=4, valign=Gtk.Align.CENTER,
            margin_end=6,
        )
        if activity is not None:
            lbl = Gtk.Label(label=f"{activity:,}")
            lbl.set_xalign(1.0)
            lbl.set_css_classes(["title-4"])
            lbl.set_tooltip_text(tr("Activity"))
            vbox.append(lbl)
            top = max(ACTIVITY_MAX, activity)  # never overflow the bar
            bar = Gtk.LevelBar(min_value=0, max_value=top, value=activity)
            bar.set_tooltip_text(tr("Activity: {value} / {max}",
                                    value=f"{activity:,}", max=f"{ACTIVITY_MAX:,}"))
            bar.set_mode(Gtk.LevelBarMode.CONTINUOUS)
            bar.set_css_classes(["personal"])
            bar.set_halign(Gtk.Align.END)
            bar.set_size_request(140, 8)
            bar.set_valign(Gtk.Align.CENTER)
            vbox.append(bar)
        row.add_suffix(vbox)

        # eye icon when below threshold
        if sre_active and rating is not None and rating <= low:
            icon = Gtk.Image.new_from_icon_name("eye-open-negative-filled-symbolic")
            icon.set_tooltip_text(tr("At or below rating threshold"))
            row.add_suffix(icon)
        note_button = Gtk.Button(icon_name="document-edit-symbolic")
        note_button.set_tooltip_text(tr("Recruitment notes"))
        note_button.connect("clicked", self.on_edit_note, m)
        row.add_suffix(note_button)
        return row

    # ---- overview -----------------------------------------------------------#

    @staticmethod
    def _fmt_datetime(iso: str) -> str:
        """e.g. '03 December 2026, 09:50 UTC' — always English."""
        try:
            parsed = dt.datetime.fromisoformat(iso)
            return (f"{fmt_day(parsed.date())}, "
                    f"{parsed.hour:02d}:{parsed.minute:02d} UTC")
        except ValueError:
            return iso

    @staticmethod
    def _stat_card(value: str, caption: str) -> Gtk.Widget:
        card = Adw.Bin()
        card.set_css_classes(["card", "stat-card"])
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        v = Gtk.Label(label=value)
        v.set_xalign(0.0)
        v.set_css_classes(["stat-value"])
        c = Gtk.Label(label=caption)
        c.set_xalign(0.0)
        c.set_css_classes(["stat-caption", "dim-label"])
        inner.append(v)
        inner.append(c)
        card.set_child(inner)
        return card

    def render_wtvector(self):
        child = self.wtv_stats_box.get_first_child()
        while child:
            self.wtv_stats_box.remove(child)
            child = self.wtv_stats_box.get_first_child()
        for listbox in (self.wtv_clans_list, self.wtv_records_list):
            child = listbox.get_first_child()
            while child:
                listbox.remove(child)
                child = listbox.get_first_child()

        if not self.data or not self.cfg.get("wtvector_enabled"):
            self.wtv_title.set_text("WTVector")
            self.wtv_status.set_text(tr("No data yet"))
            return

        if "wtvector" not in self.data:  # asked for, not answered yet
            self.wtv_title.set_text(self.data["tag"])
            self.wtv_status.set_text(tr("Loading…"))
            return

        vector = self.data["wtvector"] or {}
        clan = vector.get("clan")
        self.wtv_title.set_text(clan["tag"] if clan else self.data["tag"])
        if vector.get("error"):
            status = tr(
                "Could not load WTVector data: {error}", error=vector["error"])
        elif clan:
            status = tr(
                "From WTVector · updated {date}",
                date=self._fmt_datetime(vector["fetched_at"]),
            )
        else:
            status = tr("No data yet")
        if clan and clan.get("rank"):
            status += (
                f" · {tr('Rank')} {clan['rank']}/{clan['clans_count']}")
        self.wtv_status.set_text(status)

        if clan:
            stats = [
                (f"{clan['rating']:,}", tr("Rating")),
                (f"{clan['battles']:,}", tr("Battles")),
                (f"{clan['wins']:,}", tr("Wins")),
                (f"{clan['win_rate']:.1f} %", tr("Win rate")),
                (str(clan["players"]), tr("Members")),
            ]
            for value, caption in stats:
                self.wtv_stats_box.append(self._stat_card(value, caption))

        for leader in vector.get("clan_leaders") or []:
            row = Adw.ActionRow(
                use_markup=False,
                title=f"{leader['rank']}. {leader['tag']}",
                subtitle=(
                    f"{leader['rating']:,} · {leader['battles']:,} "
                    f"{tr('Battles')}"
                ),
            )
            self.wtv_clans_list.append(row)

        board_labels = {
            "rating": tr("Rating"),
            "winRate": tr("Win rate"),
            "kd": "K/D",
            "sr": "SR",
        }
        for board in vector.get("records") or []:
            self.wtv_records_list.append(Adw.ActionRow(
                title=board_labels.get(board["key"], board["key"])))
            for position, entry in enumerate(board.get("entries") or [], 1):
                row = Adw.ActionRow(
                    use_markup=False,
                    title=f"{position}. {entry['name']}",
                    subtitle=(
                        f"{entry['value']:,.1f} · {entry['battles']:,} "
                        f"{tr('Battles')}"
                    ),
                )
                self.wtv_records_list.append(row)

    def render_overview(self):
        d = self.data
        members = d["members"]
        acts = [m["activity"] for m in members if m["activity"]]
        avg_act = sum(acts) / len(acts) if acts else 0.0
        ratings = [m["personal_rating"] for m in members if m["personal_rating"]]
        avg_rating = sum(ratings) / len(ratings) if ratings else 0.0

        self.overview_title.set_text(d["name"] or d["tag"])
        self.overview_date.set_text(
            tr("Updated {date}", date=self._fmt_datetime(d["fetched_at"])))
        self.set_title(d["name"] or APP_NAME)
        ev = (evolution(members, self.history,
                        dt.date.fromisoformat(d["fetched_at"][:10]))
              if is_complete(d) else None)
        self.overview_change.set_visible(ev is not None)
        if ev:
            self.overview_change.set_text(format_evolution(ev))

        # squadron description (hidden when the page has none)
        description = (d.get("description") or "").strip()
        if description:
            self.description_label.set_text(description)
            self.description_card.set_visible(True)
        else:
            self.description_card.set_visible(False)

        # rebuild stat cards
        child = self.stats_box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.stats_box.remove(child)
            child = nxt
        self.stats_box.append(self._stat_card(f"{d['members_count']}", tr("Members")))
        self.stats_box.append(self._stat_card(f"{len(acts)}", tr("With activity")))
        self.stats_box.append(
            self._stat_card(f"{avg_act:,.0f}", tr("Avg activity (active members)"))
        )
        if ratings:  # personal rating only counts during SRE
            self.stats_box.append(
                self._stat_card(f"{avg_rating:,.0f}", tr("Avg SRE rating"))
            )

        self.histogram.queue_draw()

    def draw_histogram(self, area, cr, width, height):
        # GTK swallows exceptions raised in draw callbacks: a failure here
        # would leave the chart half-drawn (e.g. baseline only) with no
        # visible error, so we log explicitly.
        try:
            self._draw_histogram_inner(cr, width, height)
        except Exception:
            import traceback
            traceback.print_exc()

    def _draw_histogram_inner(self, cr, width, height):
        if not self.data:
            return
        values = [
            m["activity"] for m in self.data["members"] if m["activity"] is not None
        ]
        if not values:
            return
        # bar 0 = no activity at all, then 10 equal steps up to ACTIVITY_MAX
        n_steps = 10
        step = ACTIVITY_MAX / n_steps
        bins = [0] * (n_steps + 1)
        for v in values:
            bins[0 if v <= 0 else min(int(-(-v // step)), n_steps)] += 1
        n_bins = len(bins)
        peak = max(bins) or 1

        left, right, top, bottom = 8, 8, 22, 44
        plot_h = height - top - bottom
        bar_w = (width - left - right) / n_bins
        purple = Gdk.RGBA(); purple.parse("#6d4aff")
        warn = Gdk.RGBA(); warn.parse("#e5a50a")
        bar_bg = Gdk.RGBA(); bar_bg.parse("#9a9996")

        cr.set_font_size(10)

        cr.set_source_rgba(0.55, 0.55, 0.55, 0.9)
        cr.set_line_width(1.0)
        cr.move_to(left, height - bottom + 0.5)
        cr.line_to(width - right, height - bottom + 0.5)
        cr.stroke()

        for i, count in enumerate(bins):
            x = left + i * bar_w + 3
            w = bar_w - 6
            bh = plot_h * count / peak
            y = height - bottom - bh

            rgba = (warn if i == 0 else purple) if count else bar_bg
            cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, 0.85)
            rounded_rect_path(cr, x, y, w, bh, min(6, w / 2))
            cr.fill()

            if count:
                cr.set_source_rgba(0.6, 0.6, 0.6, 1.0)
                label = str(count)
                tw = cr.text_extents(label)[2]
                cr.move_to(x + (w - tw) / 2, y - 6)
                cr.show_text(label)

            tick = "0" if i == 0 else f"{round(i * step):,}"
            cr.set_source_rgba(0.55, 0.55, 0.55, 1.0)
            tw = cr.text_extents(tick)[2]
            cr.move_to(x + (w - tw) / 2, height - bottom + 14)
            cr.show_text(tick)

        caption = tr(
            "distribution of activity: none, then steps of {step} up to {max}",
            step=f"{step:,.0f}", max=f"{ACTIVITY_MAX:,}",
        )
        cr.set_source_rgba(0.45, 0.45, 0.45, 1.0)
        tw = cr.text_extents(caption)[2]
        cr.move_to((width - tw) / 2, height - 6)
        cr.show_text(caption)

    # ---- history ----------------------------------------------------------- #

    def _season_history(self) -> list[tuple]:
        """Snapshots of the current season (all of them if it is unknown),
        because ratings restart each season."""
        if not self.schedule:
            return self.history
        start = self.schedule["season_start"]
        end = self.schedule["season_end"]
        return [(d, m) for d, m in self.history if start <= d <= end]

    def _member_points(self) -> list[tuple]:
        item = self.member_pick.get_selected_item()
        if item is None:
            return []
        name = item.get_string()
        return [(d, (m.get(name) or {}).get("activity")) for d, m in self.history]

    def _reload_notes(self):
        self.notes = load_notes(self.data["tag"]) if self.data else {}

    def _reload_history(self):
        """Read the history of the shown squadron into self.history."""
        try:
            self.history = load_history(self.data["tag"]) if self.data else []
            self.history_error = ""
        except (OSError, sqlite3.Error, ValueError) as exc:
            self.history = []
            self.history_error = tr("Could not read history: {error}", error=exc)

    def render_history(self):
        if not self.data:
            return
        self._reload_history()
        if self.history_error:
            self.history_note.set_text(self.history_error)
        else:
            self.history_note.set_text(
                tr("Recorded days: {count}", count=len(self.history)))
        has_rating = any(average_rating(m) for _, m in self._season_history())
        self.rating_heading.set_visible(has_rating)
        self.rating_card.set_visible(has_rating)

        child = self.changes_list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.changes_list.remove(child)
            child = nxt
        changes = roster_changes(self.history)
        for day, joined, left in changes[:30]:
            parts = []
            if joined:
                parts.append(tr("Joined: {names}", names=", ".join(joined)))
            if left:
                parts.append(tr("Left: {names}", names=", ".join(left)))
            self.changes_list.append(Adw.ActionRow(
                use_markup=False, title=fmt_day(day), subtitle="\n".join(parts)))
        if not changes:
            self.changes_list.append(Adw.ActionRow(title=(
                tr("No change recorded") if len(self.history) > 1
                else tr("Needs at least two recorded days"))))

        names = sorted((m["name"] for m in self.data["members"]), key=str.lower)
        item = self.member_pick.get_selected_item()
        selected = item.get_string() if item else None
        self.member_pick.set_model(Gtk.StringList.new(names))
        if selected in names:
            self.member_pick.set_selected(names.index(selected))
        for area in (self.avg_chart, self.active_chart, self.count_chart,
                     self.member_chart, self.rating_chart):
            area.queue_draw()

    # ---- SRE / season schedule --------------------------------------------- #

    def render_sre_ranking(self):
        members = self.data["members"]
        ranking = sre_ranking(members)

        child = self.sre_ranking_list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.sre_ranking_list.remove(child)
            child = nxt

        self.sre_ranking_box.set_visible(True)
        self.sre_ranking_list.set_visible(bool(ranking))
        if not ranking:
            self.sre_ranking_note.set_text(
                tr("No member has taken part in the SRE yet."))
            return
        self.sre_ranking_note.set_text(tr(
            "Participants: {count} of {total}",
            count=len(ranking), total=len(members)))
        for position, m in ranking:
            row = Adw.ActionRow(use_markup=False, title=m["name"],
                                subtitle=rank_label(m["rank"]))
            number = Gtk.Label(label=str(position), width_chars=3, xalign=1.0)
            number.set_css_classes(["heading", "numeric"])
            row.add_prefix(number)
            rating = Gtk.Label(label=f"{m['personal_rating']:,}")
            rating.set_css_classes(["title-4", "numeric"])
            rating.set_tooltip_text(tr("Clan rating"))
            row.add_suffix(rating)
            self.sre_ranking_list.append(row)

    def render_schedule(self):
        s = self.schedule
        if not s:
            return
        today = dt.date.today()
        total_days = max((s["season_end"] - s["season_start"]).days, 1)
        elapsed = (today - s["season_start"]).days
        frac = min(max(elapsed / total_days, 0.0), 1.0)
        days_left = max((s["season_end"] - today).days, 0)

        current = None
        if s.get("current_week") is not None:
            current = next(
                (w for w in s["weeks"] if w["num"] == s["current_week"]), None)
        if current is None:
            for w in s["weeks"]:
                if w["start"] <= today <= w["end"]:
                    current = w
                    break
        if current is None and today > s["season_end"]:
            status = tr("Season ended")
        elif current is None and today < s["season_start"]:
            status = tr("Season not started yet")
        else:
            status = None

        self.sre_title.set_text(s["title"])
        updated = self._fmt_datetime(s["fetched_at"])
        if s["source"] == "file":
            self.sre_updated.set_text(
                tr("From GitHub · updated {date}", date=updated))
        elif s["source"] == "wtvector":
            self.sre_updated.set_text(
                tr("From WTVector · updated {date}", date=updated))
        else:
            self.sre_updated.set_text(
                tr("From forum.warthunder.com · updated {date}", date=updated))

        sessions = s.get("sessions") or []
        if sessions:
            lines = [tr("Sessions")]
            for session in sessions:
                start = session.get("startsAt")
                end = session.get("endsAt")
                if not start or not end:
                    continue
                region = session.get("region") or ""
                lines.append(
                    f"{region}: {self._fmt_datetime(start)} — "
                    f"{self._fmt_datetime(end)}")
            self.sre_sessions.set_text("\n".join(lines))
            self.sre_sessions.set_visible(True)
        else:
            self.sre_sessions.set_text("")
            self.sre_sessions.set_visible(False)

        # stat cards: start, end, days left / current max BR
        child = self.sre_stats_box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.sre_stats_box.remove(child)
            child = nxt
        self.sre_stats_box.append(self._stat_card(
            fmt_day_abbr(s["season_start"]), tr("Season start")))
        self.sre_stats_box.append(self._stat_card(
            fmt_day_abbr(s["season_end"]), tr("Season end")))
        if status:
            self.sre_stats_box.append(self._stat_card(status, tr("Status")))
        elif current:
            self.sre_stats_box.append(self._stat_card(
                f"{current['br']:g}", tr("Current max BR")))

        # season progress bar
        self.sre_progress.set_value(frac)
        if status:
            self.sre_progress_label.set_text(status)
        else:
            if current and current["num"] is not None:
                week_txt = tr("Week {num} (max BR {br})",
                              num=current["num"], br=f"{current['br']:g}")
            elif current:
                week_txt = tr("End-of-season bracket (max BR {br})",
                              br=f"{current['br']:g}")
            else:
                week_txt = ""
            self.sre_progress_label.set_text(tr(
                "Day {day} of {total} · {left} days left · {week}",
                day=max(elapsed, 0), total=total_days, left=days_left,
                week=week_txt,
            ))

        # weekly brackets list
        child = self.sre_weeks_list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.sre_weeks_list.remove(child)
            child = nxt

        for w in s["weeks"]:
            if w["num"] is not None:
                heading = tr("Week {num} — Max BR {br}",
                             num=w["num"], br=f"{w['br']:g}")
            else:
                heading = tr("End of season — Max BR {br}", br=f"{w['br']:g}")
            if w.get("starts_at") and w.get("ends_at"):
                dates = (
                    f"{self._fmt_datetime(w['starts_at'])} — "
                    f"{self._fmt_datetime(w['ends_at'])}"
                )
            else:
                dates = (
                    f"{fmt_day_month_abbr(w['start'])} — {fmt_day_abbr(w['end'])}"
                )
            row = Adw.ActionRow(title=heading, subtitle=dates)
            today_in = current is w or w["start"] <= today <= w["end"]
            if today_in:
                row.add_css_class("sre-current")
                icon = Gtk.Image.new_from_icon_name("media-playback-start-symbolic")
                icon.set_tooltip_text(tr("Current week"))
                row.add_suffix(icon)
            elif w["end"] < today:
                icon = Gtk.Image.new_from_icon_name("emblem-ok-symbolic")
                icon.set_css_classes(["dim-label"])
                icon.set_tooltip_text(tr("Past"))
                row.add_suffix(icon)
            self.sre_weeks_list.append(row)

    def show_toast(self, text: str):
        self.toast_overlay.add_toast(Adw.Toast.new(text))


def _rating_key(m):
    return m["personal_rating"] or 0


# id -> (label, key, descending by default)
SORT_OPTIONS = {
    "rating": (N_("Rating"), _rating_key, True),
    "activity": (N_("Activity"), lambda m: m["activity"] or 0, True),
    "name": (N_("Name"), lambda m: m["name"].casefold(), False),
    "rank": (N_("Rank"), lambda m: -RANKS.index(m["rank"]), True),
    # DD.MM.YYYY -> (year, month, day); newest first
    "joined": (N_("Date joined"), lambda m: m["joined"].split(".")[::-1], True),
}


def sort_members(members: list[dict], sort_by: str, reverse: bool) -> list[dict]:
    """Sort by one of SORT_OPTIONS; equal values stay in alphabetical order.
    ``reverse`` flips the natural direction of the chosen criterion."""
    _, key, descending = SORT_OPTIONS.get(sort_by, SORT_OPTIONS["rating"])
    by_name = sorted(members, key=lambda m: m["name"].casefold())
    return sorted(by_name, key=key, reverse=descending != reverse)


def keyboard_action(keyval: int, state: int) -> str | None:
    if not state & Gdk.ModifierType.CONTROL_MASK:
        return None
    if keyval == Gdk.KEY_r:
        return "refresh"
    if keyval == Gdk.KEY_e:
        return "export"
    return None


# --------------------------------------------------------------------------- #
# Application                                                                 #
# --------------------------------------------------------------------------- #

class App(Adw.Application):
    def __init__(self, start_hidden: bool = False):
        super().__init__(
            application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE
        )
        self.start_hidden = start_hidden  # --background: start in the tray
        self.win = None

    def do_activate(self):
        first = self.win is None
        if first:
            self.win = MainWindow(self)
        if first and self.start_hidden and self.win.can_start_hidden():
            return  # only the tray icon; the window opens from it
        self.win.present()


def main():
    if "--snapshot" in sys.argv[1:]:
        sys.exit(run_snapshot())
    App(start_hidden="--background" in sys.argv[1:]).run([])


if __name__ == "__main__":
    main()

