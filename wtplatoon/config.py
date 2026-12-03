# SPDX-License-Identifier: MIT
import json
import logging
import os
from pathlib import Path

log = logging.getLogger(__name__)


def _xdg(var: str, fallback: str) -> Path:
    value = os.environ.get(var, "")
    return Path(value) if os.path.isabs(value) else Path.home() / fallback


CONFIG_DIR = _xdg("XDG_CONFIG_HOME", ".config") / "wt-platoon"
CONFIG_FILE = CONFIG_DIR / "config.json"
CACHE_DIR = _xdg("XDG_CACHE_HOME", ".cache") / "wt-platoon"
AVATAR_DIR = CACHE_DIR / "avatars"


def load_config() -> dict:
    defaults = {
        "squadron_tag": "", "min_rating": 500,
        "fetch_avatars": True, "statshark_url": "",
    }
    try:
        saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        return {**defaults, **saved}
    except FileNotFoundError:
        return defaults
    except (OSError, ValueError, TypeError) as exc:
        log.warning("Could not read %s: %s", CONFIG_FILE, exc)
        return defaults


def save_config(cfg: dict) -> bool:
    """Write the config; return False (and log why) if that failed."""
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except OSError as exc:
        log.warning("Could not save %s: %s", CONFIG_FILE, exc)
        return False
    return True
