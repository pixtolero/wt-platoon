# SPDX-License-Identifier: MIT
"""Cairo helpers."""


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
