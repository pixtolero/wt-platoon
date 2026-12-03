# SPDX-License-Identifier: MIT
import json
import logging
import re

import requests
from bs4 import BeautifulSoup

from .config import CACHE_DIR
from .http import UA
from .utils import _to_int

log = logging.getLogger(__name__)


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
    try:
        return parse_statshark(resp.text, url)
    except ValueError as exc:
        page = CACHE_DIR / "last_statshark.html"
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            page.write_bytes(resp.content)
        except OSError as write_exc:
            log.warning("Could not save debug page: %s", write_exc)
            raise exc
        raise ValueError(f"{exc} Page saved to {page}") from exc


def parse_statshark(html: str, url: str) -> dict:
    """Parse the server-rendered shell of a StatShark squadron page."""
    soup = BeautifulSoup(html, "html.parser")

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
        except ValueError:
            log.debug("Ignoring invalid JSON-LD block")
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
        raise ValueError(
            "StatShark returned no usable data (site is protected by "
            "Cloudflare / rendered in browser)."
        )
    return data
