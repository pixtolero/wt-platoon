# SPDX-License-Identifier: MIT
"""Small pure helpers."""


def _to_int(text: str):
    try:
        return int(text.replace(",", "").replace(" ", "")
                    .replace("\u00a0", "").replace("'", "")
                    .replace(".", "").strip())
    except (TypeError, ValueError):
        return None
