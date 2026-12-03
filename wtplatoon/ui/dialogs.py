# SPDX-License-Identifier: MIT
from typing import TYPE_CHECKING

from gi.repository import Adw, Gtk

from ..config import save_config

if TYPE_CHECKING:
    from .window import MainWindow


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

        page.add(group)
        page.add(avatars_group)
        page.add(statshark_group)
        self.add(page)

        self._initial = dict(app_window.cfg)
        self.tag_row.connect("apply", self._on_apply)
        self.min_rating.connect("notify::value", self._on_apply)
        self.avatars_row.connect("notify::active", self._on_apply)
        self.statshark_row.connect("apply", self._on_apply)
        # text typed but not validated is saved when the window closes
        self.connect("close-request", self._on_close)

    def _on_apply(self, *args):
        self.app_window.cfg["squadron_tag"] = self.tag_row.get_text().strip()
        self.app_window.cfg["min_rating"] = int(self.min_rating.get_value())
        self.app_window.cfg["fetch_avatars"] = self.avatars_row.get_active()
        self.app_window.cfg["statshark_url"] = self.statshark_row.get_text().strip()
        if not save_config(self.app_window.cfg):
            self.app_window.show_toast("Could not save settings.")

    def _on_close(self, *args):
        self._on_apply()
        self.app_window.on_settings_closed(self._initial)
        return False  # let the window close
