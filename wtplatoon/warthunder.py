# SPDX-License-Identifier: MIT
import datetime as dt
import logging
import re
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from .config import CACHE_DIR
from .http import UA
from .utils import _to_int

log = logging.getLogger(__name__)
DESCRIPTION_END_RE = re.compile(
    r"(?i)(date of creation|clan stat|squadron rating|personal clan)"
)
DEBUG_HTML = CACHE_DIR / "last_fetch.html"
DATE_RE = re.compile(r"\d{2}\.\d{2}\.\d{4}")
RANKS = ["Commander", "Deputy", "Officer", "Sergeant", "Private"]
JUNK_LINE_RE = re.compile(
    r"(?i)(squadron rating|personal clan|date of entry|clan stat|leaderboard"
    r"|number of players|\(rb\)|^n/a$)"
)


def _parse_table(soup: BeautifulSoup) -> list[dict]:
    """Primary parser: real <tr>/<td> rows.

    Column layout (warthunder.com claninfo, EN):
      [#, nickname, squadron rating, personal clan rating, rank, date of entry]
    """
    members = []
    for tr in soup.select("tr"):
        tds = tr.find_all("td")
        if len(tds) < 5:
            continue
        cells = [td.get_text(" ", strip=True) for td in tds]
        if not cells[0].isdigit():
            continue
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
            "sqb_rating": nums[0] if len(nums) >= 2 else None,
            "personal_rating": nums[-1] if nums else None,
            "joined": cells[-1],
        })
    return members


def _parse_text(soup: BeautifulSoup) -> list[dict]:
    """Fallback parser: markup-independent, walks stripped text tokens."""
    lines = [
        ln for ln in (s.strip() for s in soup.stripped_strings)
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
            "sqb_rating": nums[0] if len(nums) >= 2 else None,
            "personal_rating": nums[-1],
            "joined": date,
        })
        expected_idx += 1

    for line in lines:
        buf.append(line)
        if DATE_RE.fullmatch(line):
            close_record(buf)
            buf = []

    return members


def fetch_squadron(tag: str) -> dict:
    """Fetch and parse the public claninfo page for a squadron tag."""
    url = f"https://warthunder.com/en/community/claninfo/{quote(tag, safe='')}"
    resp = requests.get(url, headers=UA, timeout=30)
    resp.raise_for_status()
    try:
        return parse_squadron(resp.text, tag)
    except ValueError as exc:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            DEBUG_HTML.write_bytes(resp.content)
        except OSError as write_exc:
            log.warning("Could not save debug page: %s", write_exc)
            raise exc
        raise ValueError(
            f"{exc} (HTTP {resp.status_code}). Raw page saved to {DEBUG_HTML}."
        ) from exc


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


def parse_squadron(html: str, tag: str) -> dict:
    """Parse a claninfo page. Raises ValueError if no member is found."""
    soup = BeautifulSoup(html, "html.parser")

    members = _parse_table(soup) or _parse_text(soup)
    if not members:
        raise ValueError("No members parsed")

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
