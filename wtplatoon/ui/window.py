# SPDX-License-Identifier: MIT
import datetime as dt
import logging
import threading
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from gi.repository import Adw, Gdk, GLib, Gtk, Pango

from ..avatars import fetch_avatar
from ..config import load_config, save_config
from ..dates import fmt_datetime, fmt_day_abbr, fmt_day_month_abbr
from ..export import write_csv
from ..season import fetch_season_schedule
from ..statshark import fetch_statshark, normalize_statshark_url
from ..warthunder import RANKS, fetch_squadron
from .dialogs import SettingsDialog, WelcomeDialog
from .drawing import rounded_rect_path
from .style import STYLE_CSS

log = logging.getLogger(__name__)
APP_NAME = "WT-Platoon"


RANK_LABELS = {
    "Commander": "Commander",
    "Deputy": "Deputy",
    "Officer": "Officer",
    "Sergeant": "Sergeant",
    "Private": "Private",
}
MAX_RATING = 4000  # personal clan rating display ceiling for progress bars


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=APP_NAME)
        self.cfg = load_config()
        self.data = None
        self.schedule = None
        self.statshark = None
        self.rank_filter: str | None = None   # active rank chip filter
        self._avatar_requested: set[str] = set()
        self._textures: dict[str, Gdk.Texture] = {}
        self._pool = ThreadPoolExecutor(max_workers=8)
        self.set_default_size(960, 720)

        css = Gtk.CssProvider()
        css.load_from_string(STYLE_CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        self.toast_overlay = Adw.ToastOverlay()
        self.banner = Adw.Banner(button_label="Open settings")
        self.banner.connect("button-clicked", lambda *_: self.open_settings())

        self.view_stack = Adw.ViewStack()
        switcher = Adw.ViewSwitcher(
            stack=self.view_stack, policy=Adw.ViewSwitcherPolicy.WIDE
        )

        header = Adw.HeaderBar(title_widget=switcher)
        btn_refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Refresh")
        btn_refresh.connect("clicked", self.on_refresh)
        btn_csv = Gtk.Button(icon_name="document-save-symbolic", tooltip_text="Export CSV")
        btn_csv.connect("clicked", self.on_export_csv)
        btn_prefs = Gtk.MenuButton(icon_name="open-menu-symbolic")
        popover = Gtk.PopoverMenu()
        prefs_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, margin_top=6,
            margin_bottom=6, margin_start=6, margin_end=6,
        )
        prefs_action = Gtk.Button(label="Preferences…")
        prefs_action.connect("clicked", lambda *_: self.open_settings())
        prefs_box.append(prefs_action)
        popover.set_child(prefs_box)
        btn_prefs.set_popover(popover)

        for b in (btn_refresh, btn_csv, btn_prefs):
            header.pack_end(b)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(header)

        self.search = Gtk.SearchEntry(placeholder_text="Filter members…")
        self.search.connect("search-changed", self.on_search_changed)

        # rank colour legend (clickable: filters the member list by rank)
        rank_legend = self.build_rank_legend()

        self.members_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.members_list.set_css_classes(["boxed-list"])

        members_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        members_inner.append(self.search)
        members_inner.append(rank_legend)
        members_inner.append(self.members_list)
        members_clamp = Adw.Clamp(child=members_inner, tightening_threshold=640)
        members_page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_top=12, margin_bottom=24, margin_start=12, margin_end=12,
        )
        members_page.append(members_clamp)
        members_scroll = Gtk.ScrolledWindow(child=members_page, vexpand=True)

        # --- overview page -------------------------------------------------- #
        self.overview_title = Gtk.Label(xalign=0.0)
        self.overview_title.set_css_classes(["title-2"])
        self.overview_title.set_wrap(True)
        self.overview_title.set_xalign(0)
        self.overview_date = Gtk.Label(xalign=0.0)
        self.overview_date.set_css_classes(["dim-label", "caption"])
        self.overview_date.set_xalign(0)

        self.description_label = Gtk.Label(xalign=0.0)
        self.description_label.set_wrap(True)
        self.description_label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.description_label.set_xalign(0)
        self.description_label.set_css_classes(["body"])
        self.description_card = Adw.Bin(child=self.description_label)
        self.description_card.set_css_classes(["card", "description-card"])
        self.description_card.set_visible(False)  # shown only if a description exists

        self.stats_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=12, homogeneous=True
        )

        # --- StatShark summary card (optional, hidden until configured) ------ #
        self.statshark_card = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=8,
            css_classes=["card", "description-card"],
        )
        self.statshark_head = Gtk.Label(xalign=0.0)
        self.statshark_head.set_css_classes(["heading"])
        self.statshark_head.set_xalign(0)
        self.statshark_head.set_wrap(True)
        self.statshark_body = Gtk.Label(xalign=0.0)
        self.statshark_body.set_wrap(True)
        self.statshark_body.set_xalign(0)
        self.statshark_open_btn = Gtk.Button(
            label="Open on StatShark",
            css_classes=["flat"],
        )
        self.statshark_open_btn.set_halign(Gtk.Align.START)
        self.statshark_open_btn.connect("clicked", self.on_open_statshark)
        self.statshark_card.append(self.statshark_head)
        self.statshark_card.append(self.statshark_body)
        self.statshark_card.append(self.statshark_open_btn)
        self.statshark_card.set_visible(False)

        self.histogram = Gtk.DrawingArea()
        self.histogram.set_content_height(260)
        self.histogram.set_draw_func(self.draw_histogram)
        hist_card = Adw.Bin(child=self.histogram)
        hist_card.set_css_classes(["card"])
        hist_card.set_margin_top(4)

        overview_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        overview_inner.append(self.overview_title)
        overview_inner.append(self.overview_date)
        overview_inner.append(self.stats_box)
        overview_inner.append(self.description_card)
        overview_inner.append(self.statshark_card)
        overview_inner.append(hist_card)
        overview_clamp = Adw.Clamp(child=overview_inner, tightening_threshold=640)
        overview_page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_top=18, margin_bottom=24, margin_start=12, margin_end=12,
        )
        overview_page.append(overview_clamp)
        overview_scroll = Gtk.ScrolledWindow(child=overview_page, vexpand=True)

        # --- SRE page (SQB season schedule) ---------------------------------- #
        self.sre_title = Gtk.Label(xalign=0.0)
        self.sre_title.set_css_classes(["title-2"])
        self.sre_title.set_wrap(True)
        self.sre_title.set_xalign(0)
        self.sre_updated = Gtk.Label(xalign=0.0)
        self.sre_updated.set_css_classes(["dim-label", "caption"])
        self.sre_updated.set_xalign(0)

        self.sre_stats_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=12, homogeneous=True
        )

        self.sre_progress = Gtk.LevelBar(min_value=0.0, max_value=1.0, value=0.0)
        self.sre_progress.set_mode(Gtk.LevelBarMode.CONTINUOUS)
        self.sre_progress.set_css_classes(["season"])
        self.sre_progress.set_valign(Gtk.Align.CENTER)
        self.sre_progress_label = Gtk.Label(xalign=0.0)
        self.sre_progress_label.set_css_classes(["caption", "dim-label"])
        self.sre_progress_label.set_xalign(0)

        progress_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        progress_box.set_css_classes(["card", "description-card"])
        progress_box.append(self.sre_progress_label)
        progress_box.append(self.sre_progress)

        self.sre_weeks_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.sre_weeks_list.set_css_classes(["boxed-list"])

        sre_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        sre_inner.append(self.sre_title)
        sre_inner.append(self.sre_updated)
        sre_inner.append(self.sre_stats_box)
        sre_inner.append(progress_box)
        sre_inner.append(self.sre_weeks_list)
        sre_clamp = Adw.Clamp(child=sre_inner, tightening_threshold=640)
        sre_page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_top=18, margin_bottom=24, margin_start=12, margin_end=12,
        )
        sre_page.append(sre_clamp)
        sre_scroll = Gtk.ScrolledWindow(child=sre_page, vexpand=True)

        self.view_stack.add_titled_with_icon(
            members_scroll, "members", "Members",
            icon_name="system-users-symbolic",
        )
        self.view_stack.add_titled_with_icon(
            overview_scroll, "overview", "Overview",
            icon_name="chart-bar-symbolic",
        )
        self.view_stack.add_titled_with_icon(
            sre_scroll, "sre", "SRE",
            icon_name="x-office-calendar-symbolic",
        )

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.append(self.banner)
        content.append(self.view_stack)
        toolbar.set_content(content)
        self.toast_overlay.set_child(toolbar)
        self.set_content(self.toast_overlay)

        # startup behaviour:
        #  - season schedule + statshark summary fetched unconditionally
        #  - tag configured -> auto-fetch the squadron list, else welcome dialog
        GLib.idle_add(self.on_refresh_schedule)
        GLib.idle_add(self.on_refresh_statshark)
        if self.cfg["squadron_tag"]:
            GLib.idle_add(self.on_refresh)
        else:
            GLib.idle_add(self.show_welcome)

    # ---- widgets ----------------------------------------------------------- #

    @staticmethod
    def build_rank_dot(rank: str) -> Gtk.Widget:
        """Small coloured dot used in member rows and the legend."""
        dot = Gtk.Box()
        dot.set_size_request(13, 13)
        dot.set_valign(Gtk.Align.CENTER)
        dot.add_css_class("rank-badge")
        dot.add_css_class(f"rank-{rank}")
        return dot

    def build_rank_legend(self) -> Gtk.Widget:
        """Clickable legend: one chip per rank; click filters the list."""
        flow = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            homogeneous=True, column_spacing=6, row_spacing=6,
            max_children_per_line=5, min_children_per_line=2,
        )
        self.legend_flow = flow
        return flow

    def refresh_rank_legend(self):
        """(Re)build the legend chips with current member counts and the
        active-filter highlight."""
        child = self.legend_flow.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.legend_flow.remove(child)
            child = nxt

        counts = {rank: 0 for rank in RANKS}
        if self.data:
            for m in self.data["members"]:
                if m["rank"] in counts:
                    counts[m["rank"]] += 1

        for rank in RANKS:
            chip = Gtk.Button()
            chip.set_has_frame(False)
            chip.set_css_classes(["rank-legend-chip"])
            chip.set_tooltip_text(
                f"Filter by {RANK_LABELS[rank]}"
                if self.rank_filter != rank
                else "Clear rank filter"
            )
            inner = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL, spacing=6,
                valign=Gtk.Align.CENTER,
            )
            inner.append(self.build_rank_dot(rank))
            label = Gtk.Label(
                label=f"{RANK_LABELS[rank]} ({counts[rank]})"
                if self.data
                else RANK_LABELS[rank]
            )
            inner.append(label)
            chip.set_child(inner)
            if self.rank_filter == rank:
                chip.add_css_class("chip-active")
            chip.connect("clicked", self._on_chip_clicked, rank)
            self.legend_flow.insert(chip, -1)

    def _on_chip_clicked(self, _btn: Gtk.Button, rank: str):
        """Toggle a single-rank filter; clicking the active chip clears it."""
        self.rank_filter = None if self.rank_filter == rank else rank
        self.refresh_rank_legend()
        self.render_members(self.search.get_text().lower())

    # ---- actions ---------------------------------------------------------- #

    def show_welcome(self):
        WelcomeDialog(self).present(self)
        return GLib.SOURCE_REMOVE

    def open_settings(self, *args):
        SettingsDialog(self).present()

    def on_refresh(self, *args):
        tag = self.cfg["squadron_tag"]
        if not tag:
            self.show_welcome()
            return GLib.SOURCE_REMOVE
        self.banner.set_title(f"Fetching squadron '{tag}'…")
        self.banner.set_revealed(True)
        threading.Thread(target=self._fetch_worker, args=(tag,), daemon=True).start()
        return GLib.SOURCE_REMOVE

    def on_refresh_schedule(self, *args):
        threading.Thread(
            target=self._fetch_schedule_worker, daemon=True
        ).start()
        return GLib.SOURCE_REMOVE

    def on_refresh_statshark(self, *args):
        url = normalize_statshark_url(self.cfg.get("statshark_url", ""))
        if not url:
            return GLib.SOURCE_REMOVE
        self.cfg["statshark_url"] = url  # store the normalized form
        save_config(self.cfg)
        threading.Thread(
            target=self._fetch_statshark_worker, args=(url,), daemon=True
        ).start()
        return GLib.SOURCE_REMOVE

    def on_open_statshark(self, *args):
        url = self.statshark["url"] if self.statshark else (
            normalize_statshark_url(self.cfg.get("statshark_url", ""))
        )
        if url:
            webbrowser.open(url)

    def _fetch_worker(self, tag: str):
        try:
            data = fetch_squadron(tag)
            GLib.idle_add(self._on_data, data)
        except Exception as exc:
            log.warning("fetch worker failed: %s", exc)
            GLib.idle_add(self._on_error, str(exc))

    def _fetch_schedule_worker(self):
        try:
            sched = fetch_season_schedule()
            GLib.idle_add(self._on_schedule, sched)
        except Exception as exc:
            log.warning("fetch schedule worker failed: %s", exc)
            GLib.idle_add(self._on_schedule_error, str(exc))

    def _fetch_statshark_worker(self, url: str):
        try:
            data = fetch_statshark(url)
            GLib.idle_add(self._on_statshark, data)
        except Exception as exc:
            log.warning("fetch statshark worker failed: %s", exc)
            GLib.idle_add(self._on_statshark_error, str(exc))

    def _on_data(self, data: dict):
        self.banner.set_revealed(False)
        self.data = data
        self._avatar_requested.clear()
        self.refresh_rank_legend()
        self.render_members(self.search.get_text().lower())
        self.render_overview()
        self.view_stack.set_visible_child_name("members")
        self.show_toast(f"Loaded {len(data['members'])} members.")
        return GLib.SOURCE_REMOVE

    def _on_error(self, message: str):
        self.banner.set_title(message[:150])
        self.banner.set_revealed(True)
        return GLib.SOURCE_REMOVE

    def _on_schedule(self, sched: dict):
        self.schedule = sched
        self.render_schedule()
        return GLib.SOURCE_REMOVE

    def _on_schedule_error(self, message: str):
        self.sre_title.set_text("SRE — season schedule unavailable")
        self.sre_updated.set_text(message[:200])
        child = self.sre_weeks_list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.sre_weeks_list.remove(child)
            child = nxt
        err = Adw.ActionRow(title="Could not load the season schedule")
        err.set_subtitle(message[:120])
        self.sre_weeks_list.append(err)
        return GLib.SOURCE_REMOVE

    def _on_statshark(self, data: dict):
        self.statshark = data
        self.render_statshark()
        return GLib.SOURCE_REMOVE

    def _on_statshark_error(self, message: str):
        self.statshark = None
        self.render_statshark_error(message)
        return GLib.SOURCE_REMOVE

    def on_search_changed(self, entry):
        if self.data:
            self.render_members(entry.get_text().lower())

    def on_export_csv(self, *args):
        if not self.data:
            self.show_toast("Nothing to export yet.")
            return
        out = Path.home() / (
            f"squadron_{quote(self.data['tag'], safe='')}_{dt.date.today():%Y%m%d}.csv"
        )
        try:
            write_csv(out, self.data["members"])
        except OSError as exc:
            self.show_toast(f"CSV export failed: {exc.strerror}")
            return
        self.show_toast(f"CSV exported: {out}")

    def on_settings_closed(self, before: dict):
        """Apply what changed while the settings window was open."""
        if self.cfg["squadron_tag"] != before["squadron_tag"]:
            self.on_refresh()
        elif self.data:
            self.render_members(self.search.get_text().lower())
        if self.cfg["statshark_url"] != before["statshark_url"]:
            self.statshark = None
            self.statshark_card.set_visible(False)
            self.on_refresh_statshark()

    # ---- rendering -------------------------------------------------------- #

    def render_members(self, needle: str):
        child = self.members_list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.members_list.remove(child)
            child = nxt

        members = self.data["members"] if self.data else []
        low = int(self.cfg["min_rating"])
        rows = [m for m in members if needle in m["name"].lower()]
        if self.rank_filter:
            rows = [m for m in rows if m["rank"] == self.rank_filter]
        rows.sort(key=_rating_key, reverse=True)
        flagged_count = sum(1 for m in rows if (m["personal_rating"] or 0) <= low)

        filter_note = f" · rank: {RANK_LABELS[self.rank_filter]}" \
            if self.rank_filter else ""
        header = Adw.ActionRow(
            title=(f"{len(rows)} shown{filter_note} · "
                   f"{flagged_count} at or below rating {low}")
        )
        self.members_list.append(header)

        for m in rows:
            self.members_list.append(self.build_member_row(m, low))

        if self.cfg["fetch_avatars"]:
            for m in rows:
                self.request_avatar(m["name"])

    def build_member_row(self, m: dict, low: int) -> Adw.ActionRow:
        rating = m["personal_rating"]
        row = Adw.ActionRow(use_markup=False, title=m["name"])

        # avatar slot (placeholder icon until fetched)
        avatar = Gtk.Image.new_from_icon_name("avatar-default-symbolic")
        avatar.set_pixel_size(36)
        avatar.set_css_classes(["avatar-img", "dim-label"])
        row.add_prefix(avatar)
        row._avatar = avatar  # type: ignore[attr-defined]
        row._member_name = m["name"]  # type: ignore[attr-defined]

        # rank color dot
        dot = self.build_rank_dot(m["rank"])
        dot.set_tooltip_text(m["rank"])
        row.add_prefix(dot)

        # subtitle
        pct = f" · {rating / MAX_RATING * 100:.0f}% of {MAX_RATING}" \
            if rating is not None else ""
        row.set_subtitle(f"{m['rank']} · joined {m['joined']}{pct}")

        # right side: rating value + progress bar
        vbox = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=4, valign=Gtk.Align.CENTER,
            margin_end=6,
        )
        if rating is not None:
            lbl = Gtk.Label(label=f"{rating:,}")
            lbl.set_xalign(1.0)
            lbl.set_css_classes(["title-4"])
            vbox.append(lbl)
            bar = Gtk.LevelBar(min_value=0, max_value=MAX_RATING, value=rating)
            bar.set_mode(Gtk.LevelBarMode.CONTINUOUS)
            bar.set_css_classes(["personal"])
            bar.set_halign(Gtk.Align.END)
            bar.set_size_request(140, 8)
            bar.set_valign(Gtk.Align.CENTER)
            vbox.append(bar)
        row.add_suffix(vbox)

        # eye icon when below threshold
        if rating is not None and rating <= low:
            icon = Gtk.Image.new_from_icon_name("eye-open-negative-filled-symbolic")
            icon.set_tooltip_text("At or below rating threshold")
            row.add_suffix(icon)
        return row

    # ---- avatars ----------------------------------------------------------- #

    def request_avatar(self, name: str):
        if name in self._textures:
            self._apply_avatar(name)  # row was rebuilt by search/filter
            return
        if name in self._avatar_requested:
            return
        self._avatar_requested.add(name)
        future = self._pool.submit(fetch_avatar, name)
        future.add_done_callback(lambda f: GLib.idle_add(self._on_avatar, name, f))

    def _on_avatar(self, name: str, future):
        try:
            path = future.result()
            if path is None:
                return GLib.SOURCE_REMOVE
            self._textures[name] = Gdk.Texture.new_from_filename(str(path))
        except Exception:
            log.warning("Could not load avatar for %s", name, exc_info=True)
            return GLib.SOURCE_REMOVE
        self._apply_avatar(name)
        return GLib.SOURCE_REMOVE

    def _apply_avatar(self, name: str):
        child = self.members_list.get_first_child()
        while child:
            if getattr(child, "_member_name", None) == name:
                img: Gtk.Image = child._avatar  # type: ignore[attr-defined]
                img.set_from_paintable(self._textures[name])
                img.remove_css_class("dim-label")
                child.set_size_request(-1, 52)
            child = child.get_next_sibling()

    # ---- overview -----------------------------------------------------------#

    @staticmethod
    def _stat_card(value: str, caption: str) -> Gtk.Widget:
        card = Adw.Bin()
        card.set_css_classes(["card", "stat-card"])
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        v = Gtk.Label(label=value)
        v.set_xalign(0.0)
        v.set_css_classes(["stat-value"])
        c = Gtk.Label(label=caption)
        c.set_xalign(0.0)
        c.set_css_classes(["stat-caption", "dim-label"])
        inner.append(v)
        inner.append(c)
        card.set_child(inner)
        return card

    def render_overview(self):
        d = self.data
        members = d["members"]
        ratings = [m["personal_rating"] for m in members if m["personal_rating"]]
        avg = sum(ratings) / len(ratings) if ratings else 0.0
        active = sum(1 for r in ratings if r > 0)

        self.overview_title.set_text(d["name"] or d["tag"])
        self.overview_date.set_text(f"Updated {fmt_datetime(d['fetched_at'])}")
        self.set_title(d["name"] or APP_NAME)

        # squadron description (hidden when the page has none)
        description = (d.get("description") or "").strip()
        if description:
            self.description_label.set_text(description)
            self.description_card.set_visible(True)
        else:
            self.description_card.set_visible(False)

        # rebuild stat cards
        child = self.stats_box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.stats_box.remove(child)
            child = nxt
        self.stats_box.append(self._stat_card(f"{d['members_count']}", "Members"))
        self.stats_box.append(self._stat_card(f"{active}", "Active this season"))
        self.stats_box.append(
            self._stat_card(f"{avg:,.0f}", "Avg personal rating")
        )

        self.histogram.queue_draw()

    def render_statshark(self):
        d = self.statshark
        if not d:
            return
        self.statshark_card.set_visible(True)
        self.statshark_head.set_text("StatShark")
        bits = [f"Squadron: {d['name']}"] if d.get("name") else []
        if d.get("members") is not None:
            bits.append(f"{d['members']} members")
        if d.get("battles") is not None:
            bits.append(f"{d['battles']} battles")
        if d.get("win_rate") is not None:
            bits.append(f"{d['win_rate']:g}% win rate")
        if d.get("sq_rating") is not None:
            bits.append(f"Squadron rating: {d['sq_rating']:,}")
        self.statshark_body.set_text(" · ".join(bits) or "No summary data found.")

    def render_statshark_error(self, message: str):
        url = normalize_statshark_url(self.cfg.get("statshark_url", ""))
        if not url:
            self.statshark_card.set_visible(False)
            return
        # keep the card visible with the 'open in browser' escape hatch,
        # since the full data lives on the site itself
        self.statshark_card.set_visible(True)
        self.statshark_head.set_text("StatShark")
        self.statshark_body.set_text(
            "Summary unavailable automatically (Cloudflare protection). "
            "Open the page in your browser for full stats."
        )

    def draw_histogram(self, area, cr, width, height):
        # GTK swallows exceptions raised in draw callbacks: a failure here
        # would leave the chart half-drawn (e.g. baseline only) with no
        # visible error, so we log explicitly.
        try:
            self._draw_histogram_inner(cr, width, height)
        except Exception:
            log.exception("Could not draw the histogram")

    def _draw_histogram_inner(self, cr, width, height):
        if not self.data:
            return
        ratings = [
            m["personal_rating"] for m in self.data["members"]
            if m["personal_rating"] is not None
        ]
        if not ratings:
            return
        n_bins = 10
        bins = [0] * n_bins
        for r in ratings:
            bins[min(int(r // (MAX_RATING / n_bins)), n_bins - 1)] += 1
        peak = max(bins) or 1

        left, right, top, bottom = 8, 8, 22, 44
        plot_h = height - top - bottom
        bar_w = (width - left - right) / n_bins
        purple = Gdk.RGBA(); purple.parse("#6d4aff")
        bar_bg = Gdk.RGBA(); bar_bg.parse("#9a9996")

        cr.set_font_size(10)

        cr.set_source_rgba(0.55, 0.55, 0.55, 0.9)
        cr.set_line_width(1.0)
        cr.move_to(left, height - bottom + 0.5)
        cr.line_to(width - right, height - bottom + 0.5)
        cr.stroke()

        for i, count in enumerate(bins):
            x = left + i * bar_w + 3
            w = bar_w - 6
            bh = plot_h * count / peak
            y = height - bottom - bh

            rgba = purple if count else bar_bg
            cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, 0.85)
            rounded_rect_path(cr, x, y, w, bh, min(6, w / 2))
            cr.fill()

            if count:
                cr.set_source_rgba(0.6, 0.6, 0.6, 1.0)
                label = str(count)
                tw = cr.text_extents(label)[2]
                cr.move_to(x + (w - tw) / 2, y - 6)
                cr.show_text(label)

            tick = str(int(i * MAX_RATING / n_bins))
            cr.set_source_rgba(0.55, 0.55, 0.55, 1.0)
            tw = cr.text_extents(tick)[2]
            cr.move_to(x + (w - tw) / 2, height - bottom + 14)
            cr.show_text(tick)

        caption = f"distribution of personal clan rating (0 – {MAX_RATING:,})"
        cr.set_source_rgba(0.45, 0.45, 0.45, 1.0)
        tw = cr.text_extents(caption)[2]
        cr.move_to((width - tw) / 2, height - 6)
        cr.show_text(caption)

    # ---- SRE / season schedule --------------------------------------------- #

    def render_schedule(self):
        s = self.schedule
        if not s:
            return
        today = dt.date.today()
        total_days = max((s["season_end"] - s["season_start"]).days, 1)
        elapsed = (today - s["season_start"]).days
        frac = min(max(elapsed / total_days, 0.0), 1.0)
        days_left = max((s["season_end"] - today).days, 0)

        current = None
        for w in s["weeks"]:
            if w["start"] <= today <= w["end"]:
                current = w
                break
        if current is None and today > s["season_end"]:
            status = "Season ended"
        elif current is None and today < s["season_start"]:
            status = "Season not started yet"
        else:
            status = None

        self.sre_title.set_text(s["title"])
        self.sre_updated.set_text(
            f"From forum.warthunder.com · updated {fmt_datetime(s['fetched_at'])}"
        )

        # stat cards: start, end, days left / current max BR
        child = self.sre_stats_box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.sre_stats_box.remove(child)
            child = nxt
        self.sre_stats_box.append(self._stat_card(
            fmt_day_abbr(s["season_start"]), "Season start"))
        self.sre_stats_box.append(self._stat_card(
            fmt_day_abbr(s["season_end"]), "Season end"))
        if status:
            self.sre_stats_box.append(self._stat_card(status, "Status"))
        elif current:
            self.sre_stats_box.append(self._stat_card(
                f"{current['br']:g}", "Current max BR"))

        # season progress bar
        self.sre_progress.set_value(frac)
        if status:
            self.sre_progress_label.set_text(status)
        else:
            week_txt = (
                f"Week {current['num']} (max BR {current['br']:g})"
                if current and current["num"] is not None
                else f"End-of-season bracket (max BR {current['br']:g})"
                if current else ""
            )
            self.sre_progress_label.set_text(
                f"Day {max(elapsed, 0)} of {total_days} · "
                f"{days_left} days left · {week_txt}"
            )

        # weekly brackets list
        child = self.sre_weeks_list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.sre_weeks_list.remove(child)
            child = nxt

        for w in s["weeks"]:
            if w["num"] is not None:
                heading = f"Week {w['num']} — Max BR {w['br']:g}"
            else:
                heading = f"End of season — Max BR {w['br']:g}"
            dates = (
                f"{fmt_day_month_abbr(w['start'])} — {fmt_day_abbr(w['end'])}"
            )
            row = Adw.ActionRow(title=heading, subtitle=dates)
            today_in = w["start"] <= today <= w["end"]
            if today_in:
                row.add_css_class("sre-current")
                icon = Gtk.Image.new_from_icon_name("media-playback-start-symbolic")
                icon.set_tooltip_text("Current week")
                row.add_suffix(icon)
            elif w["end"] < today:
                icon = Gtk.Image.new_from_icon_name("emblem-ok-symbolic")
                icon.set_css_classes(["dim-label"])
                icon.set_tooltip_text("Past")
                row.add_suffix(icon)
            self.sre_weeks_list.append(row)

    def show_toast(self, text: str):
        self.toast_overlay.add_toast(Adw.Toast.new(text))


def _rating_key(m):
    return m["personal_rating"] or 0
