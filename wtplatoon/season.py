# SPDX-License-Identifier: MIT
import datetime as dt
import logging
import re
import xml.etree.ElementTree as ET

import requests

from .http import UA

log = logging.getLogger(__name__)


SEASON_FEED_URL = (
    "https://forum.warthunder.com/t/"
    "season-schedule-for-squadron-battles-01-11-31-12-2026/4446.rss"
)
SEASON_FEED_SEARCH = (
    'https://forum.warthunder.com/search.json?q='
    'title%3A%22Season%20Schedule%20for%20Squadron%20Battles%22%20order%3Alatest'
)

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
    except (requests.RequestException, ValueError, AttributeError) as exc:
        log.warning("Season topic search failed, using fallback: %s", exc)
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
    return parse_season_feed(resp.content, url)


def parse_season_feed(content: bytes, url: str) -> dict:
    """Parse the RSS feed of a season schedule topic."""
    root = ET.fromstring(content)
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
