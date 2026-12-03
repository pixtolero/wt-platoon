# SPDX-License-Identifier: MIT
import csv
from pathlib import Path


def _safe(value):
    """Stop spreadsheets from running web-sourced text as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_csv(path: Path, members: list[dict]) -> None:
    fields = ["name", "rank", "personal_rating", "sqb_rating", "joined"]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(fields)
        for member in members:
            writer.writerow([_safe(member[f]) for f in fields])
