# SPDX-License-Identifier: MIT
import hashlib
import logging
import re
import time
from pathlib import Path
from urllib.parse import quote, urljoin

import requests
from bs4 import BeautifulSoup

from .config import AVATAR_DIR
from .http import UA

log = logging.getLogger(__name__)


# Whole words only: "ava" must not match "java" or "available".
AVATAR_HINT_RE = re.compile(
    r"(?<![a-z])(ava|avatars?|userpic|profile-pic)(?![a-z])", re.IGNORECASE
)
MISS_TTL = 7 * 24 * 3600  # retry a profile without avatar after a week


def avatar_path(name: str) -> Path:
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:16]
    return AVATAR_DIR / f"{digest}.img"


def find_avatar_urls(html: str, page_url: str) -> list[str]:
    """Return absolute URLs of the images that look like an avatar."""
    urls = []
    for img in BeautifulSoup(html, "html.parser").find_all("img"):
        src = img.get("src") or ""
        hints = " ".join([src, *(img.get("class") or []), img.get("alt") or ""])
        if src and AVATAR_HINT_RE.search(hints):
            urls.append(urljoin(page_url, src))
    return urls


def _recent_miss(marker: Path) -> bool:
    try:
        return time.time() - marker.stat().st_mtime < MISS_TTL
    except OSError:
        return False


def fetch_avatar(name: str) -> Path | None:
    """Best-effort avatar fetch from the public profile page. Cached.

    "No avatar" is cached too; network and server errors are not.
    """
    cached = avatar_path(name)
    if cached.exists():
        return cached
    marker = cached.with_suffix(".miss")
    if _recent_miss(marker):
        return None
    try:
        url = f"https://warthunder.com/en/community/userinfo/?nick={quote(name, safe='')}"
        resp = requests.get(url, headers=UA, timeout=20)
        resp.raise_for_status()
        for src in find_avatar_urls(resp.text, url):
            image = requests.get(src, headers=UA, timeout=20)
            image.raise_for_status()
            if len(image.content) > 512:
                AVATAR_DIR.mkdir(parents=True, exist_ok=True)
                cached.write_bytes(image.content)
                return cached
        AVATAR_DIR.mkdir(parents=True, exist_ok=True)
        marker.touch()
    except (requests.RequestException, OSError) as exc:
        log.debug("Avatar fetch failed for %s: %s", name, exc)
    return None
