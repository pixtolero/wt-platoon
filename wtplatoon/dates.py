# SPDX-License-Identifier: MIT
import datetime as dt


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


def fmt_datetime(iso: str) -> str:
    """e.g. '03 December 2026, 09:50 UTC' - always English."""
    try:
        parsed = dt.datetime.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{fmt_day(parsed.date())}, {parsed.hour:02d}:{parsed.minute:02d} UTC"
