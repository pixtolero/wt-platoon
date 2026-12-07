#!/usr/bin/env python3
# WT-Platoon — War Thunder squadron manager
# Copyright (c) 2026 pixtolero
# SPDX-License-Identifier: MIT
#
# Fetches public squadron data from warthunder.com, shows members,
# filters/sorts them, and exports to CSV. Also fetches the current
# Squadron Battles season schedule from forum.warthunder.com and
# best-effort summary data from a user-provided statshark.net URL.
#
# Dependencies (Arch/CachyOS):
#   sudo pacman -S python-gobject gtk4 libadwaita python-requests python-beautifulsoup4
# Run:  python wt-platoon.py

# Single source of truth for the version (read by scripts/release.py and install.sh).
__version__ = "1.0.0"

import sys

if __name__ == "__main__" and "--version" in sys.argv[1:]:
    print(f"wt-platoon {__version__}")
    sys.exit(0)

import csv
import datetime as dt
import hashlib
import json
import re
import sqlite3
import threading
import webbrowser
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from urllib.parse import quote
from pathlib import Path

import requests
from bs4 import BeautifulSoup

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib, Gio, Gdk, Pango  # noqa: E402

APP_ID = "io.github.pixtolero.WTPlatoon"
APP_NAME = "WT-Platoon"
CONFIG_DIR = Path.home() / ".config" / "wt-platoon"
CONFIG_FILE = CONFIG_DIR / "config.json"
CACHE_DIR = Path.home() / ".cache" / "wt-platoon"
AVATAR_DIR = CACHE_DIR / "avatars"
DEBUG_HTML = CACHE_DIR / "last_fetch.html"
HISTORY_DB = Path.home() / ".local" / "share" / "wt-platoon" / "history.db"
UA = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:130.0) Gecko/20100101 Firefox/130.0",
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

DATE_RE = re.compile(r"\d{2}\.\d{2}\.\d{4}")
RANKS = ["Commander", "Deputy", "Officer", "Sergeant", "Private"]
RANK_LABELS = {
    "Commander": "Commander",
    "Deputy": "Deputy",
    "Officer": "Officer",
    "Sergeant": "Sergeant",
    "Private": "Private",
}
JUNK_LINE_RE = re.compile(
    r"(?i)(squadron rating|personal clan|date of entry|clan stat|leaderboard"
    r"|number of players|\(rb\)|^n/a$)"
)
DESCRIPTION_END_RE = re.compile(
    r"(?i)(date of creation|clan stat|squadron rating|personal clan)"
)
ACTIVITY_MAX = 3960  # maximum activity in the game

# Locale-independent English month names — strftime('%B'/'%b') depends on
# the system locale (fr_FR on the author's machine) and would leak French
# into this English-language UI, so we format dates ourselves.
MONTHS_EN = ["January", "February", "March", "April", "May", "June",
             "July", "August", "September", "October", "November", "December"]
MONTHS_ABBR_EN = [m[:3] for m in MONTHS_EN]


def fmt_day(date: dt.date) -> str:
    """e.g. '03 December 2026' (long English month, no locale dependency)."""
    return f"{date.day:02d} {MONTHS_EN[date.month - 1]} {date.year}"


def fmt_day_abbr(date: dt.date) -> str:
    """e.g. '03 Dec 2026'."""
    return f"{date.day:02d} {MONTHS_ABBR_EN[date.month - 1]} {date.year}"


def fmt_day_month_abbr(date: dt.date) -> str:
    """e.g. '03 Dec' (no year)."""
    return f"{date.day:02d} {MONTHS_ABBR_EN[date.month - 1]}"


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

# statshark.net helpers ------------------------------------------------------ #
STATSHARK_ID_RE = re.compile(r"/squadron/(\d+)")
# SEO meta description, e.g.:
# "War Thunder squadron [=TAG=] Name: 128 members, 34 battles, 62% win rate.
#  Squadron rating and roster on StatShark."
STATSHARK_META_RE = re.compile(
    r"War Thunder squadron\s+(?P<name>.+?):\s*"
    r"(?P<members>[\d\s,\.]+)\s*members?,?\s*"
    r"(?P<battles>[\d\s,\.]+)\s*battles?,?\s*"
    r"(?P<winrate>\d+(?:[.,]\d+)?)\s*%\s*win rate",
    re.IGNORECASE,
)
# "Squadron rating: 20,455,000" (seen in indexed snippets / page shell)
STATSHARK_RATING_RE = re.compile(
    r"squadron rating[^0-9]{0,15}([\d\s,\.\u00a0']+)",
    re.IGNORECASE,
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
.avatar-img { border-radius: 8px; }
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
# Config                                                                      #
# --------------------------------------------------------------------------- #

def load_config() -> dict:
    defaults = {
        "squadron_tag": "", "min_rating": 500,
        "fetch_avatars": True, "statshark_url": "",
        "discord_webhook": "",
        "sort_by": "rating", "sort_reverse": False,
    }
    try:
        saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        return {**defaults, **saved}
    except Exception:
        return defaults


def save_config(cfg: dict) -> None:
    try:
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


def save_snapshot(data: dict, path: Path = HISTORY_DB) -> bool:
    """Store a fetched squadron, replacing an earlier one of the same day (UTC).

    Returns False without writing if members are missing from the list, as a
    partial page would later look like departures.
    """
    members = data["members"]
    if len(members) < data["members_count"]:
        return False
    tag, day = data["tag"].lower(), data["fetched_at"][:10]
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(HISTORY_SCHEMA)
        with db:  # one transaction
            db.execute("DELETE FROM snapshots WHERE tag = ? AND day = ?", (tag, day))
            snapshot_id = db.execute(
                "INSERT INTO snapshots (tag, day, fetched_at) VALUES (?, ?, ?)",
                (tag, day, data["fetched_at"]),
            ).lastrowid
            db.executemany(
                "INSERT OR REPLACE INTO member_stats VALUES (?, ?, ?, ?, ?, ?)",
                [(snapshot_id, m["name"], m["rank"], m["personal_rating"],
                  m["activity"], m["joined"]) for m in members],
            )
    return True


def load_history(tag: str, path: Path = HISTORY_DB) -> list[tuple]:
    """[(date, {member name: personal rating}), ...], oldest first."""
    if not path.exists():
        return []
    days: dict[str, dict] = {}
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute(
            "SELECT s.day, m.name, m.personal_rating FROM snapshots s "
            "JOIN member_stats m ON m.snapshot_id = s.id "
            "WHERE s.tag = ? ORDER BY s.day", (tag.lower(),)
        )
        for day, name, rating in rows:
            days.setdefault(day, {})[name] = rating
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


def average_rating(members: dict):
    ratings = [r for r in members.values() if r]
    return sum(ratings) / len(ratings) if ratings else None


def draw_line_chart(cr, width, height, points):
    """Line chart of [(date, value or None), ...]; None leaves a gap."""
    values = [v for _, v in points if v is not None]
    cr.set_font_size(11)
    cr.set_source_rgba(0.55, 0.55, 0.55, 1.0)
    if not values:
        cr.move_to(12, height / 2)
        cr.show_text("No data yet")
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
        return text[len("clan/"):].capitalize()
    return text


def _parse_table(soup: BeautifulSoup) -> list[dict]:
    """Primary parser: real <tr>/<td> rows.

    Column layout (warthunder.com claninfo, EN):
      [#, nickname, personal clan rating, activity, rank, date of entry]
    """
    members = []
    for tr in soup.select("tr"):
        tds = tr.find_all("td")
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
        idx_pos = None
        for i, tok in enumerate(rec):
            if tok.isdigit() and int(tok) == expected_idx:
                idx_pos = i
                break
        if idx_pos is None:
            return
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
        expected_idx += 1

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
            f"No members parsed (HTTP {resp.status_code}, "
            f"{len(resp.content)} bytes). Raw page saved to {DEBUG_HTML}."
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


def fetch_season_schedule() -> dict:
    """Fetch and parse the current SQB season schedule from the forum RSS."""
    url = _resolve_season_feed_url()
    resp = requests.get(url, headers=UA, timeout=20)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    item = root.find("channel/item")
    if item is None:
        raise ValueError("RSS feed has no item")
    title = (item.findtext("title") or "").strip()
    description = (item.findtext("description") or "").strip()

    tm = TITLE_DATES_RE.search(title)
    if not tm:
        raise ValueError(f"Could not parse season dates from title: {title!r}")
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


# --------------------------------------------------------------------------- #
# StatShark summary (best effort: SEO meta only, site is JS+Cloudflare)       #
# --------------------------------------------------------------------------- #

def normalize_statshark_url(url: str) -> str | None:
    """Return a canonical https://statshark.net/squadron/<id> URL, or None."""
    url = (url or "").strip()
    if not url:
        return None
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    m = STATSHARK_ID_RE.search(url)
    if not m:
        return None
    return f"https://statshark.net/squadron/{m.group(1)}"


def fetch_statshark(url: str) -> dict:
    """Best-effort fetch of a statshark squadron page.

    The site is a JS SPA behind Cloudflare, so a plain HTTP client usually
    only gets the server-rendered SEO shell: <title>, meta description and
    og: tags. Those carry: full name with tag, members count, battles and
    win rate; indexed snippets also show a squadron rating figure, which we
    additionally look for in the whole shell text and JSON-LD blocks.
    Anything more requires a real browser — if the shell is not enough,
    we surface that honestly instead of crashing.
    """
    resp = requests.get(url, headers=UA, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    meta_desc = ""
    tag_meta = soup.find("meta", attrs={"name": "description"})
    if tag_meta and tag_meta.get("content"):
        meta_desc = tag_meta["content"].strip()
    if not meta_desc:
        og_desc = soup.find("meta", attrs={"property": "og:description"})
        if og_desc and og_desc.get("content"):
            meta_desc = og_desc["content"].strip()

    data = {"url": url, "source": None}
    mm = STATSHARK_META_RE.search(meta_desc or "")
    if mm:
        data.update({
            "source": "meta",
            "name": mm.group("name").strip(),
            "members": _to_int(mm.group("members")),
            "battles": _to_int(mm.group("battles")),
            "win_rate": float(mm.group("winrate").replace(",", ".")),
        })

    # squadron rating: search the meta description first, then the whole
    # shell text and JSON-LD blocks (indexed snippets show it exists)
    haystacks = [meta_desc or "", soup.get_text(" ", strip=True)]
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            haystacks.append(json.dumps(json.loads(script.string or ""),
                                        ensure_ascii=False))
        except Exception:
            pass
    for hay in haystacks:
        rm = STATSHARK_RATING_RE.search(hay or "")
        if rm:
            rating = _to_int(rm.group(1))
            if rating:
                data["sq_rating"] = rating
                break

    title_tag = soup.find("title")
    if title_tag:
        data["title"] = title_tag.get_text(" ", strip=True)
    og_img = soup.find("meta", attrs={"property": "og:image"})
    if og_img and og_img.get("content"):
        data["image"] = og_img["content"]

    if data["source"] is None and "sq_rating" not in data:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            (CACHE_DIR / "last_statshark.html").write_bytes(resp.content)
        except Exception:
            pass
        raise ValueError(
            "StatShark returned no usable data (site is protected by "
            "Cloudflare / rendered in browser). Page saved to "
            f"{CACHE_DIR / 'last_statshark.html'}"
        )
    return data


# --------------------------------------------------------------------------- #
# Discord webhook (manual send of the general squadron stats)                 #
# --------------------------------------------------------------------------- #

DISCORD_WEBHOOK_RE = re.compile(
    r"https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+"
)


def build_discord_payload(data: dict) -> dict:
    """General stats only: no member names are sent."""
    members = data["members"]
    ratings = [m["personal_rating"] for m in members
               if m["personal_rating"] is not None]
    active = sum(1 for r in ratings if r > 0)
    average = sum(r for r in ratings if r > 0) / active if active else 0
    ranks = "\n".join(
        f"{rank}: {sum(1 for m in members if m['rank'] == rank)}" for rank in RANKS
    )
    fields = [
        ("Members", str(data["members_count"])),
        ("Active this season", str(active)),
        ("Avg personal rating", f"{average:,.0f}"),
        ("Best personal rating", f"{max(ratings, default=0):,}"),
        ("Ranks", ranks),
    ]
    return {
        "allowed_mentions": {"parse": []},  # web text must never ping anyone
        "embeds": [{
            "title": (data["name"] or data["tag"])[:256],
            "color": 0x6D4AFF,
            "fields": [{"name": n, "value": v, "inline": True} for n, v in fields],
            "footer": {"text": "WT-Platoon"},
            "timestamp": data["fetched_at"],
        }],
    }


def send_discord(webhook: str, data: dict) -> None:
    """Post the stats. Errors never contain the webhook URL (it is a secret)."""
    if not DISCORD_WEBHOOK_RE.fullmatch(webhook):
        raise ValueError("Invalid Discord webhook URL.")
    try:
        resp = requests.post(webhook, json=build_discord_payload(data),
                             timeout=20, allow_redirects=False)
    except requests.RequestException:
        raise ValueError("Could not reach Discord.") from None
    if not 200 <= resp.status_code < 300:
        raise ValueError(f"Discord refused the message (HTTP {resp.status_code}).")


# --------------------------------------------------------------------------- #
# Avatars (best effort: one request per member, cached on disk)               #
# --------------------------------------------------------------------------- #

def avatar_path(name: str) -> Path:
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:16]
    return AVATAR_DIR / f"{digest}.img"


def fetch_avatar(name: str) -> Path | None:
    """Best-effort avatar fetch from the public profile page. Cached."""
    cached = avatar_path(name)
    if cached.exists():
        return cached
    try:
        url = f"https://warthunder.com/en/community/userinfo/?nick={quote(name)}"
        resp = requests.get(url, headers=UA, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        candidates = []
        for img in soup.find_all("img"):
            src = img.get("src") or ""
            cls = " ".join(img.get("class") or [])
            alt = img.get("alt") or ""
            if any(k in (src + cls + alt).lower()
                   for k in ("avatar", "ava", "profile-pic", "userpic")):
                candidates.append(src)
        for src in candidates:
            if not src.startswith("http"):
                src = "https://warthunder.com" + src
            data = requests.get(src, headers=UA, timeout=20).content
            if len(data) > 512:
                AVATAR_DIR.mkdir(parents=True, exist_ok=True)
                cached.write_bytes(data)
                return cached
    except Exception:
        pass
    return None


# --------------------------------------------------------------------------- #
# First-run welcome dialog                                                    #
# --------------------------------------------------------------------------- #

class WelcomeDialog(Adw.Dialog):
    """Shown at startup when no squadron tag is configured yet."""

    def __init__(self, app_window: "MainWindow"):
        super().__init__()
        self.app_window = app_window
        self.set_title("Welcome to WT-Platoon")
        self.set_child(self._build_content())
        self.set_follows_content_size(True)

    def _build_content(self) -> Gtk.Widget:
        header = Adw.HeaderBar(show_back_button=False)
        header.add_css_class("flat")

        heading = Gtk.Label()
        heading.set_markup(
            "<span size='x-large' weight='bold'>Welcome to WT-Platoon</span>\n"
            "<span alpha='70%'>Enter your squadron tag below — it's the short\n"
            "identifier shown in brackets in War Thunder (e.g. PIXTO).\n"
            "Data is fetched from the public page on warthunder.com.</span>"
        )
        heading.set_justify(Gtk.Justification.CENTER)
        heading.set_margin_top(18)
        heading.set_margin_bottom(6)

        self.tag_row = Adw.EntryRow(title="Squadron tag")
        self.tag_row.set_show_apply_button(True)

        group = Adw.PreferencesGroup(margin_top=12, margin_bottom=6)
        group.add(self.tag_row)

        btn = Gtk.Button(label="Save and fetch squadron")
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
        self.app_window.cfg["squadron_tag"] = tag
        save_config(self.app_window.cfg)
        self.force_close()
        self.app_window.on_refresh()


# --------------------------------------------------------------------------- #
# Settings dialog                                                             #
# --------------------------------------------------------------------------- #

class SettingsDialog(Adw.PreferencesWindow):
    def __init__(self, app_window: "MainWindow"):
        super().__init__(transient_for=app_window, modal=True)
        self.app_window = app_window

        page = Adw.PreferencesPage(title="General")
        group = Adw.PreferencesGroup(
            title="Squadron",
            description="Public tag used to fetch data from warthunder.com.",
        )
        self.tag_row = Adw.EntryRow(title="Squadron tag")
        self.tag_row.set_text(app_window.cfg["squadron_tag"])
        self.min_rating = Adw.SpinRow.new_with_range(0, 10000, 50)
        self.min_rating.set_title("Low personal rating threshold")
        self.min_rating.set_subtitle(
            "Members at or below this personal clan rating are flagged."
        )
        self.min_rating.set_value(float(app_window.cfg["min_rating"]))
        group.add(self.tag_row)
        group.add(self.min_rating)

        avatars_group = Adw.PreferencesGroup(
            title="Avatars",
            description=(
                "Loads each member's public profile to get their avatar "
                "(one request per member, cached locally)."
            ),
        )
        self.avatars_row = Adw.SwitchRow(title="Fetch member avatars")
        self.avatars_row.set_active(bool(app_window.cfg["fetch_avatars"]))
        avatars_group.add(self.avatars_row)

        statshark_group = Adw.PreferencesGroup(
            title="StatShark (optional)",
            description=(
                "Paste the URL of your squadron's page on statshark.net, "
                "e.g. https://statshark.net/squadron/1074879. The site is "
                "browser-rendered and protected by Cloudflare, so only "
                "summary data (members, battles, win rate, rating) is "
                "available to this app."
            ),
        )
        self.statshark_row = Adw.EntryRow(title="StatShark squadron URL")
        self.statshark_row.set_text(app_window.cfg.get("statshark_url", ""))
        self.statshark_row.set_show_apply_button(True)
        statshark_group.add(self.statshark_row)

        discord_group = Adw.PreferencesGroup(
            title="Discord (optional)",
            description=(
                "Webhook URL of the channel that receives the squadron stats. "
                "Keep it private. Nothing is sent until you choose "
                "“Send stats to Discord” in the menu."
            ),
        )
        self.discord_row = Adw.PasswordEntryRow(title="Webhook URL")
        self.discord_row.set_text(app_window.cfg.get("discord_webhook", ""))
        discord_group.add(self.discord_row)

        page.add(group)
        page.add(avatars_group)
        page.add(statshark_group)
        page.add(discord_group)
        self.add(page)

        self.tag_row.connect("apply", self._on_apply)
        self.min_rating.connect("changed", self._on_apply)
        self.avatars_row.connect("activated", self._on_apply)
        self.statshark_row.connect("apply", self._on_apply)
        self.connect("close-request", self._on_close)

    def _on_close(self, *args):
        self._on_apply()  # keep what was typed but not validated
        return False

    def _on_apply(self, *args):
        self.app_window.cfg["squadron_tag"] = self.tag_row.get_text().strip()
        self.app_window.cfg["min_rating"] = int(self.min_rating.get_value())
        self.app_window.cfg["fetch_avatars"] = self.avatars_row.get_active()
        self.app_window.cfg["statshark_url"] = self.statshark_row.get_text().strip()
        self.app_window.cfg["discord_webhook"] = self.discord_row.get_text().strip()
        save_config(self.app_window.cfg)


# --------------------------------------------------------------------------- #
# Main window                                                                 #
# --------------------------------------------------------------------------- #

class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=APP_NAME)
        self.cfg = load_config()
        self.data = None
        self.schedule = None
        self.statshark = None
        self.rank_filter: str | None = None   # active rank chip filter
        self._avatar_requested: set[str] = set()
        self._textures: dict = {}  # name -> loaded avatar
        self._pool = ThreadPoolExecutor(max_workers=8)
        self.set_default_size(960, 720)

        css = Gtk.CssProvider()
        css.load_from_string(STYLE_CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        self.toast_overlay = Adw.ToastOverlay()
        self.banner = Adw.Banner(button_label="Open settings")
        self.banner.connect("button-clicked", lambda *_: self.open_settings())

        self.view_stack = Adw.ViewStack()
        switcher = Adw.ViewSwitcher(
            stack=self.view_stack, policy=Adw.ViewSwitcherPolicy.WIDE
        )

        header = Adw.HeaderBar(title_widget=switcher)
        btn_refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Refresh")
        btn_refresh.connect("clicked", self.on_refresh)
        btn_csv = Gtk.Button(icon_name="document-save-symbolic", tooltip_text="Export CSV")
        btn_csv.connect("clicked", self.on_export_csv)
        btn_prefs = Gtk.MenuButton(icon_name="open-menu-symbolic")
        popover = Gtk.PopoverMenu()
        prefs_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, margin_top=6,
            margin_bottom=6, margin_start=6, margin_end=6,
        )
        prefs_action = Gtk.Button(label="Preferences…")
        prefs_action.connect("clicked", lambda *_: self.open_settings())
        discord_action = Gtk.Button(label="Send stats to Discord")
        discord_action.connect(
            "clicked", lambda *_: (popover.popdown(), self.on_send_discord())
        )
        prefs_box.append(discord_action)
        prefs_box.append(prefs_action)
        popover.set_child(prefs_box)
        btn_prefs.set_popover(popover)

        for b in (btn_refresh, btn_csv, btn_prefs):
            header.pack_end(b)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(header)

        self.search = Gtk.SearchEntry(placeholder_text="Filter members…")
        self.search.connect("search-changed", self.on_search_changed)

        # rank colour legend (clickable: filters the member list by rank)
        rank_legend = self.build_rank_legend()

        self.members_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.members_list.set_css_classes(["boxed-list"])

        members_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        members_inner.append(self.search)

        sort_box = Gtk.Box(spacing=6)
        sort_box.append(Gtk.Label(label="Sort by"))
        sort_ids = list(SORT_OPTIONS)
        sort_pick = Gtk.DropDown.new_from_strings(
            [SORT_OPTIONS[i][0] for i in sort_ids])
        if self.cfg["sort_by"] in sort_ids:
            sort_pick.set_selected(sort_ids.index(self.cfg["sort_by"]))
        sort_box.append(sort_pick)
        sort_reverse = Gtk.ToggleButton(
            icon_name="view-sort-descending-symbolic",
            tooltip_text="Reverse order",
            active=bool(self.cfg["sort_reverse"]),
        )
        sort_box.append(sort_reverse)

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

        # --- StatShark summary card (optional, hidden until configured) ------ #
        self.statshark_card = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=8,
            css_classes=["card", "description-card"],
        )
        self.statshark_head = Gtk.Label(xalign=0.0)
        self.statshark_head.set_css_classes(["heading"])
        self.statshark_head.set_xalign(0)
        self.statshark_head.set_wrap(True)
        self.statshark_body = Gtk.Label(xalign=0.0)
        self.statshark_body.set_wrap(True)
        self.statshark_body.set_xalign(0)
        self.statshark_open_btn = Gtk.Button(
            label="Open on StatShark",
            css_classes=["flat"],
        )
        self.statshark_open_btn.set_halign(Gtk.Align.START)
        self.statshark_open_btn.connect("clicked", self.on_open_statshark)
        self.statshark_card.append(self.statshark_head)
        self.statshark_card.append(self.statshark_body)
        self.statshark_card.append(self.statshark_open_btn)
        self.statshark_card.set_visible(False)

        self.histogram = Gtk.DrawingArea()
        self.histogram.set_content_height(260)
        self.histogram.set_draw_func(self.draw_histogram)
        hist_card = Adw.Bin(child=self.histogram)
        hist_card.set_css_classes(["card"])
        hist_card.set_margin_top(4)

        overview_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        overview_inner.append(self.overview_title)
        overview_inner.append(self.overview_date)
        overview_inner.append(self.stats_box)
        overview_inner.append(self.description_card)
        overview_inner.append(self.statshark_card)
        overview_inner.append(hist_card)
        overview_clamp = Adw.Clamp(child=overview_inner, tightening_threshold=640)
        overview_page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_top=18, margin_bottom=24, margin_start=12, margin_end=12,
        )
        overview_page.append(overview_clamp)
        overview_scroll = Gtk.ScrolledWindow(child=overview_page, vexpand=True)

        # --- SRE page (SQB season schedule) ---------------------------------- #
        self.sre_title = Gtk.Label(xalign=0.0)
        self.sre_title.set_css_classes(["title-2"])
        self.sre_title.set_wrap(True)
        self.sre_title.set_xalign(0)
        self.sre_updated = Gtk.Label(xalign=0.0)
        self.sre_updated.set_css_classes(["dim-label", "caption"])
        self.sre_updated.set_xalign(0)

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

        sre_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        sre_inner.append(self.sre_title)
        sre_inner.append(self.sre_updated)
        sre_inner.append(self.sre_stats_box)
        sre_inner.append(progress_box)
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
        heading("Arrivals and departures")
        self.changes_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.changes_list.set_css_classes(["boxed-list"])
        history_inner.append(self.changes_list)
        heading("Average personal rating")
        self.avg_chart = chart(lambda: [
            (d, average_rating(m)) for d, m in self._season_history()])
        heading("Members")
        self.count_chart = chart(lambda: [
            (d, len(m)) for d, m in self._season_history()])
        heading("Rating of one member")
        self.member_pick = Gtk.DropDown.new_from_strings([])
        self.member_pick.set_expression(
            Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        self.member_pick.set_enable_search(True)
        history_inner.append(self.member_pick)
        self.member_chart = chart(self._member_points)
        self.member_pick.connect(
            "notify::selected", lambda *_: self.member_chart.queue_draw())

        history_page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_top=18, margin_bottom=24, margin_start=12, margin_end=12,
        )
        history_page.append(
            Adw.Clamp(child=history_inner, tightening_threshold=640))
        history_scroll = Gtk.ScrolledWindow(child=history_page, vexpand=True)

        self.view_stack.add_titled_with_icon(
            members_scroll, "members", "Members",
            icon_name="system-users-symbolic",
        )
        self.view_stack.add_titled_with_icon(
            overview_scroll, "overview", "Overview",
            icon_name="chart-bar-symbolic",
        )
        self.view_stack.add_titled_with_icon(
            sre_scroll, "sre", "SRE",
            icon_name="x-office-calendar-symbolic",
        )

        self.view_stack.add_titled_with_icon(
            history_scroll, "history", "History",
            icon_name="document-open-recent-symbolic",
        )

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.append(self.banner)
        content.append(self.view_stack)
        toolbar.set_content(content)
        self.toast_overlay.set_child(toolbar)
        self.set_content(self.toast_overlay)

        # startup behaviour:
        #  - season schedule + statshark summary fetched unconditionally
        #  - tag configured -> auto-fetch the squadron list, else welcome dialog
        GLib.idle_add(self.on_refresh_schedule)
        GLib.idle_add(self.on_refresh_statshark)
        if self.cfg["squadron_tag"]:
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
                f"Filter by {RANK_LABELS[rank]}"
                if self.rank_filter != rank
                else "Clear rank filter"
            )
            inner = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL, spacing=6,
                valign=Gtk.Align.CENTER,
            )
            inner.append(self.build_rank_dot(rank))
            label = Gtk.Label(
                label=f"{RANK_LABELS[rank]} ({counts[rank]})"
                if self.data
                else RANK_LABELS[rank]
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

    def show_welcome(self):
        WelcomeDialog(self).present(self)
        return GLib.SOURCE_REMOVE

    def open_settings(self, *args):
        SettingsDialog(self).present()

    def on_refresh(self, *args):
        tag = self.cfg["squadron_tag"]
        if not tag:
            self.show_welcome()
            return GLib.SOURCE_REMOVE
        self.banner.set_title(f"Fetching squadron '{tag}'…")
        self.banner.set_revealed(True)
        threading.Thread(target=self._fetch_worker, args=(tag,), daemon=True).start()
        return GLib.SOURCE_REMOVE

    def on_refresh_schedule(self, *args):
        threading.Thread(
            target=self._fetch_schedule_worker, daemon=True
        ).start()
        return GLib.SOURCE_REMOVE

    def on_refresh_statshark(self, *args):
        url = normalize_statshark_url(self.cfg.get("statshark_url", ""))
        if not url:
            return GLib.SOURCE_REMOVE
        self.cfg["statshark_url"] = url  # store the normalized form
        save_config(self.cfg)
        threading.Thread(
            target=self._fetch_statshark_worker, args=(url,), daemon=True
        ).start()
        return GLib.SOURCE_REMOVE

    def on_open_statshark(self, *args):
        url = self.statshark["url"] if self.statshark else (
            normalize_statshark_url(self.cfg.get("statshark_url", ""))
        )
        if url:
            webbrowser.open(url)

    def _fetch_worker(self, tag: str):
        try:
            data = fetch_squadron(tag)
            GLib.idle_add(self._on_data, data)
        except Exception as exc:
            GLib.idle_add(self._on_error, str(exc))

    def _fetch_schedule_worker(self):
        try:
            sched = fetch_season_schedule()
            GLib.idle_add(self._on_schedule, sched)
        except Exception as exc:
            GLib.idle_add(self._on_schedule_error, str(exc))

    def _fetch_statshark_worker(self, url: str):
        try:
            data = fetch_statshark(url)
            GLib.idle_add(self._on_statshark, data)
        except Exception as exc:
            GLib.idle_add(self._on_statshark_error, str(exc))

    def _on_data(self, data: dict):
        self.banner.set_revealed(False)
        self.data = data
        self._avatar_requested.clear()
        self.refresh_rank_legend()
        self.render_members(self.search.get_text().lower())
        self.render_overview()
        self.view_stack.set_visible_child_name("members")
        note = ""
        try:
            if not save_snapshot(data):
                note = " Incomplete list: not saved to history."
        except (OSError, sqlite3.Error) as exc:
            print(f"Could not save history: {exc}")
            note = " Could not save history."
        self.render_history()
        self.show_toast(f"Loaded {len(data['members'])} members.{note}")
        return GLib.SOURCE_REMOVE

    def _on_error(self, message: str):
        self.banner.set_title(message[:150])
        self.banner.set_revealed(True)
        return GLib.SOURCE_REMOVE

    def _on_schedule(self, sched: dict):
        self.schedule = sched
        self.render_schedule()
        self.render_history()  # curves are limited to the current season
        return GLib.SOURCE_REMOVE

    def _on_schedule_error(self, message: str):
        self.sre_title.set_text("SRE — season schedule unavailable")
        self.sre_updated.set_text(message[:200])
        child = self.sre_weeks_list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.sre_weeks_list.remove(child)
            child = nxt
        err = Adw.ActionRow(title="Could not load the season schedule")
        err.set_subtitle(message[:120])
        self.sre_weeks_list.append(err)
        return GLib.SOURCE_REMOVE

    def _on_statshark(self, data: dict):
        self.statshark = data
        self.render_statshark()
        return GLib.SOURCE_REMOVE

    def _on_statshark_error(self, message: str):
        self.statshark = None
        self.render_statshark_error(message)
        return GLib.SOURCE_REMOVE

    def on_search_changed(self, entry):
        if self.data:
            self.render_members(entry.get_text().lower())

    def on_send_discord(self):
        webhook = self.cfg.get("discord_webhook", "")
        if not webhook:
            self.show_toast("Add a Discord webhook URL in Preferences first.")
            return
        if not self.data:
            self.show_toast("Nothing to send yet.")
            return
        threading.Thread(
            target=self._discord_worker, args=(webhook, self.data), daemon=True
        ).start()

    def _discord_worker(self, webhook: str, data: dict):
        try:
            send_discord(webhook, data)
            message = "Stats sent to Discord."
        except ValueError as exc:
            message = str(exc)
        # returns None, so idle_add runs it only once
        GLib.idle_add(self.show_toast, message)

    def on_export_csv(self, *args):
        if not self.data:
            self.show_toast("Nothing to export yet.")
            return
        out = Path.home() / (
            f"squadron_{self.data['tag']}_{dt.date.today():%Y%m%d}.csv"
        )
        with out.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                ["name", "rank", "personal_rating", "activity", "joined"]
            )
            for m in self.data["members"]:
                writer.writerow([
                    m["name"], m["rank"],
                    m["personal_rating"], m["activity"], m["joined"],
                ])
        self.show_toast(f"CSV exported: {out}")

    # ---- rendering -------------------------------------------------------- #

    def render_members(self, needle: str):
        child = self.members_list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.members_list.remove(child)
            child = nxt

        members = self.data["members"] if self.data else []
        low = int(self.cfg["min_rating"])
        rows = [m for m in members if needle in m["name"].lower()]
        if self.rank_filter:
            rows = [m for m in rows if m["rank"] == self.rank_filter]
        rows = sort_members(rows, self.cfg["sort_by"], self.cfg["sort_reverse"])
        sre_active = any(m["personal_rating"] for m in members)
        flagged_count = sum(1 for m in rows if (m["personal_rating"] or 0) <= low)

        inactive_count = sum(1 for m in rows if m["activity"] == 0)
        filter_note = f" · rank: {RANK_LABELS[self.rank_filter]}" \
            if self.rank_filter else ""
        low_note = f" · {flagged_count} at or below rating {low}" if sre_active else ""
        header = Adw.ActionRow(
            title=(f"{len(rows)} shown{filter_note}{low_note} · "
                   f"{inactive_count} with no activity")
        )
        self.members_list.append(header)

        for m in rows:
            self.members_list.append(self.build_member_row(m, low, sre_active))

        if self.cfg["fetch_avatars"]:
            for m in rows:
                self.request_avatar(m["name"])

    def build_member_row(
        self, m: dict, low: int, sre_active: bool = False
    ) -> Adw.ActionRow:
        rating = m["personal_rating"]
        row = Adw.ActionRow(title=m["name"])
        row.set_use_markup(False)

        # avatar slot (placeholder icon until fetched)
        avatar = Gtk.Image.new_from_icon_name("avatar-default-symbolic")
        avatar.set_pixel_size(36)
        avatar.set_css_classes(["avatar-img", "dim-label"])
        row.add_prefix(avatar)
        row._avatar = avatar  # type: ignore[attr-defined]
        row._member_name = m["name"]  # type: ignore[attr-defined]

        # rank color dot
        row.add_prefix(self.build_rank_dot(m["rank"]))
        row.get_last_child().set_tooltip_text(m["rank"])  # last prefix = dot

        # subtitle
        activity = m["activity"]
        # the personal rating only counts during SRE: hide it while it is 0
        sre = f" · SRE rating {rating:,}" if rating else ""
        alert = "\n⚠ No activity" if activity == 0 else ""
        row.set_subtitle(f"{m['rank']} · joined {m['joined']}{sre}{alert}")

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
            lbl.set_tooltip_text("Activity")
            vbox.append(lbl)
            top = max(ACTIVITY_MAX, activity)  # never overflow the bar
            bar = Gtk.LevelBar(min_value=0, max_value=top, value=activity)
            bar.set_tooltip_text(f"Activity: {activity:,} / {ACTIVITY_MAX:,}")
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
            icon.set_tooltip_text("At or below rating threshold")
            row.add_suffix(icon)
        return row

    # ---- avatars ----------------------------------------------------------- #

    def request_avatar(self, name: str):
        if name in self._textures:
            self._apply_avatar(name)  # the row has just been rebuilt
            return
        if name in self._avatar_requested:
            return
        self._avatar_requested.add(name)
        future = self._pool.submit(fetch_avatar, name)
        future.add_done_callback(lambda f: GLib.idle_add(self._on_avatar, name, f))

    def _on_avatar(self, name: str, future):
        path = None
        try:
            path = future.result()
        except Exception:
            pass
        if path is None:
            return False
        try:
            texture = Gdk.Texture.new_from_filename(str(path))
        except Exception:
            return False
        self._textures[name] = texture
        self._apply_avatar(name)
        return GLib.SOURCE_REMOVE

    def _apply_avatar(self, name: str):
        texture = self._textures[name]
        child = self.members_list.get_first_child()
        while child:
            if hasattr(child, "_member_name") and child._member_name == name:
                img: Gtk.Image = child._avatar  # type: ignore[attr-defined]
                img.set_from_paintable(texture)
                img.remove_css_class("dim-label")
                child.set_size_request(-1, 52)
            child = child.get_next_sibling()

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

    def render_overview(self):
        d = self.data
        members = d["members"]
        acts = [m["activity"] for m in members if m["activity"]]
        avg_act = sum(acts) / len(acts) if acts else 0.0
        ratings = [m["personal_rating"] for m in members if m["personal_rating"]]
        avg_rating = sum(ratings) / len(ratings) if ratings else 0.0

        self.overview_title.set_text(d["name"] or d["tag"])
        self.overview_date.set_text(f"Updated {self._fmt_datetime(d['fetched_at'])}")
        self.set_title(d["name"] or APP_NAME)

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
        self.stats_box.append(self._stat_card(f"{d['members_count']}", "Members"))
        self.stats_box.append(self._stat_card(f"{len(acts)}", "With activity"))
        self.stats_box.append(
            self._stat_card(f"{avg_act:,.0f}", "Avg activity (active members)")
        )
        if ratings:  # personal rating only counts during SRE
            self.stats_box.append(
                self._stat_card(f"{avg_rating:,.0f}", "Avg SRE rating")
            )

        self.histogram.queue_draw()

    def render_statshark(self):
        d = self.statshark
        if not d:
            return
        self.statshark_card.set_visible(True)
        self.statshark_head.set_text("StatShark")
        bits = [f"Squadron: {d['name']}"] if d.get("name") else []
        if d.get("members") is not None:
            bits.append(f"{d['members']} members")
        if d.get("battles") is not None:
            bits.append(f"{d['battles']} battles")
        if d.get("win_rate") is not None:
            bits.append(f"{d['win_rate']:g}% win rate")
        if d.get("sq_rating") is not None:
            bits.append(f"Squadron rating: {d['sq_rating']:,}")
        self.statshark_body.set_text(" · ".join(bits) or "No summary data found.")

    def render_statshark_error(self, message: str):
        url = normalize_statshark_url(self.cfg.get("statshark_url", ""))
        if not url:
            self.statshark_card.set_visible(False)
            return
        # keep the card visible with the 'open in browser' escape hatch,
        # since the full data lives on the site itself
        self.statshark_card.set_visible(True)
        self.statshark_head.set_text("StatShark")
        self.statshark_body.set_text(
            "Summary unavailable automatically (Cloudflare protection). "
            "Open the page in your browser for full stats."
        )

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

        caption = (
            f"distribution of activity: none, then steps of {step:,.0f} "
            f"up to {ACTIVITY_MAX:,}"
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
        return [(d, m.get(name)) for d, m in self._season_history()]

    def render_history(self):
        if not self.data:
            return
        try:
            self.history = load_history(self.data["tag"])
        except (OSError, sqlite3.Error, ValueError) as exc:
            self.history = []
            self.history_note.set_text(f"Could not read history: {exc}")
        else:
            scope = "current season" if self.schedule else "all records"
            self.history_note.set_text(
                f"{len(self.history)} day(s) recorded · curves show the {scope}"
            )

        child = self.changes_list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.changes_list.remove(child)
            child = nxt
        changes = roster_changes(self.history)
        for day, joined, left in changes[:30]:
            parts = []
            if joined:
                parts.append("Joined: " + ", ".join(joined))
            if left:
                parts.append("Left: " + ", ".join(left))
            self.changes_list.append(Adw.ActionRow(
                use_markup=False, title=fmt_day(day), subtitle="\n".join(parts)))
        if not changes:
            self.changes_list.append(Adw.ActionRow(title=(
                "No change recorded" if len(self.history) > 1
                else "Needs at least two recorded days")))

        names = sorted((m["name"] for m in self.data["members"]), key=str.lower)
        item = self.member_pick.get_selected_item()
        selected = item.get_string() if item else None
        self.member_pick.set_model(Gtk.StringList.new(names))
        if selected in names:
            self.member_pick.set_selected(names.index(selected))
        for area in (self.avg_chart, self.count_chart, self.member_chart):
            area.queue_draw()

    # ---- SRE / season schedule --------------------------------------------- #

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
        for w in s["weeks"]:
            if w["start"] <= today <= w["end"]:
                current = w
                break
        if current is None and today > s["season_end"]:
            status = "Season ended"
        elif current is None and today < s["season_start"]:
            status = "Season not started yet"
        else:
            status = None

        self.sre_title.set_text(s["title"])
        self.sre_updated.set_text(
            f"From forum.warthunder.com · updated {self._fmt_datetime(s['fetched_at'])}"
        )

        # stat cards: start, end, days left / current max BR
        child = self.sre_stats_box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.sre_stats_box.remove(child)
            child = nxt
        self.sre_stats_box.append(self._stat_card(
            fmt_day_abbr(s["season_start"]), "Season start"))
        self.sre_stats_box.append(self._stat_card(
            fmt_day_abbr(s["season_end"]), "Season end"))
        if status:
            self.sre_stats_box.append(self._stat_card(status, "Status"))
        elif current:
            self.sre_stats_box.append(self._stat_card(
                f"{current['br']:g}", "Current max BR"))

        # season progress bar
        self.sre_progress.set_value(frac)
        if status:
            self.sre_progress_label.set_text(status)
        else:
            week_txt = (
                f"Week {current['num']} (max BR {current['br']:g})"
                if current and current["num"] is not None
                else f"End-of-season bracket (max BR {current['br']:g})"
                if current else ""
            )
            self.sre_progress_label.set_text(
                f"Day {max(elapsed, 0)} of {total_days} · "
                f"{days_left} days left · {week_txt}"
            )

        # weekly brackets list
        child = self.sre_weeks_list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.sre_weeks_list.remove(child)
            child = nxt

        for w in s["weeks"]:
            if w["num"] is not None:
                heading = f"Week {w['num']} — Max BR {w['br']:g}"
            else:
                heading = f"End of season — Max BR {w['br']:g}"
            dates = (
                f"{fmt_day_month_abbr(w['start'])} — {fmt_day_abbr(w['end'])}"
            )
            row = Adw.ActionRow(title=heading, subtitle=dates)
            today_in = w["start"] <= today <= w["end"]
            if today_in:
                row.add_css_class("sre-current")
                icon = Gtk.Image.new_from_icon_name("media-playback-start-symbolic")
                icon.set_tooltip_text("Current week")
                row.add_suffix(icon)
            elif w["end"] < today:
                icon = Gtk.Image.new_from_icon_name("emblem-ok-symbolic")
                icon.set_css_classes(["dim-label"])
                icon.set_tooltip_text("Past")
                row.add_suffix(icon)
            self.sre_weeks_list.append(row)

    def show_toast(self, text: str):
        self.toast_overlay.add_toast(Adw.Toast.new(text))


def _rating_key(m):
    return m["personal_rating"] or 0


# id -> (label, key, descending by default)
SORT_OPTIONS = {
    "rating": ("Rating", _rating_key, True),
    "activity": ("Activity", lambda m: m["activity"] or 0, True),
    "name": ("Name", lambda m: m["name"].casefold(), False),
    "rank": ("Rank", lambda m: -RANKS.index(m["rank"]), True),
    # DD.MM.YYYY -> (year, month, day); newest first
    "joined": ("Date joined", lambda m: m["joined"].split(".")[::-1], True),
}


def sort_members(members: list[dict], sort_by: str, reverse: bool) -> list[dict]:
    """Sort by one of SORT_OPTIONS; equal values stay in alphabetical order.
    ``reverse`` flips the natural direction of the chosen criterion."""
    _, key, descending = SORT_OPTIONS.get(sort_by, SORT_OPTIONS["rating"])
    by_name = sorted(members, key=lambda m: m["name"].casefold())
    return sorted(by_name, key=key, reverse=descending != reverse)


# --------------------------------------------------------------------------- #
# Application                                                                 #
# --------------------------------------------------------------------------- #

class App(Adw.Application):
    def __init__(self):
        super().__init__(
            application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE
        )

    def do_activate(self):
        win = MainWindow(self)
        win.present()


def main():
    App().run([])


if __name__ == "__main__":
    main()

