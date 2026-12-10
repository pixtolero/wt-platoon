"""Tests that open the real GTK interface (no network, a throw-away home).

They need GTK 4, libadwaita, PyGObject and a display, so they are skipped
elsewhere. CI runs them under Xvfb:  xvfb-run -a python3 -m unittest discover -s tests
"""
import datetime as dt
import importlib.util
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("GTK_A11Y", "none")  # no accessibility bus in CI

try:
    import bs4  # noqa: F401
    import gi
    import requests  # noqa: F401
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk
    HAVE_GTK = bool(Gtk.init_check())  # False without a display
except (ImportError, ValueError):
    HAVE_GTK = False


def squadron(ratings: dict, days_ago: int = 0, hours_ago: int = 0) -> dict:
    """A fake squadron page: {name: (activity, personal rating)}."""
    when = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days_ago, hours=hours_ago)
    members = [{"name": name, "activity": activity, "personal_rating": rating,
                "rank": "Private", "joined": "01.02.2025"}
               for name, (activity, rating) in ratings.items()]
    return {"name": "Test squadron", "tag": "TEST", "members_count": len(members),
            "fetched_at": when.isoformat(timespec="seconds"), "members": members}


TODAY = {"zed": (80, 1500), "bob": (60, 900), "cara": (25, 300), "dan": (0, 0), "eve": (0, 0)}
YESTERDAY = {"zed": (70, 1300), "bob": (50, 900), "cara": (20, 250), "dan": (0, 0), "eve": (0, 0)}
NOBODY = {name: (act, 0) for name, (act, _) in TODAY.items()}


def walk(widget):
    yield widget
    child = widget.get_first_child()
    while child:
        yield from walk(child)
        child = child.get_next_sibling()


def _direct_children(widget):
    child = widget.get_first_child()
    while child:
        yield child
        child = child.get_next_sibling()


class FakeTray:
    instances: list = []

    def __init__(self, *args, **kwargs):
        self.started = self.stopped = 0
        FakeTray.instances.append(self)

    def start(self):
        self.started += 1
        return True

    def stop(self):
        self.stopped += 1


@unittest.skipUnless(HAVE_GTK, "GTK 4 / libadwaita / a display are not available")
class InterfaceTests(unittest.TestCase):
    counter = 0

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = tmp.name
        env = {"HOME": home, "XDG_CONFIG_HOME": f"{home}/.config",
               "XDG_DATA_HOME": f"{home}/.local/share", "XDG_CACHE_HOME": f"{home}/.cache"}
        with patch.dict(os.environ, env):
            spec = importlib.util.spec_from_file_location("wt_platoon_gui", ROOT / "wt-platoon.py")
            self.app = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.app)
        Adw.init()
        InterfaceTests.counter += 1  # one application id per test: each registers as primary
        patcher = patch.object(self.app, "APP_ID", f"io.github.pixtolero.WTPlatoonTest{InterfaceTests.counter}")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.windows = []
        self.fetched = []  # tags requested from the (fake) network
        self.page = squadron(TODAY)
        FakeTray.instances = []

        def fetch(tag):
            self.fetched.append(tag)
            return dict(self.page)

        def offline():
            raise RuntimeError("offline")

        for name, value in (("cached_squadron", lambda tag: None),
                            ("fetch_squadron", fetch),
                            ("fetch_season_schedule", offline),
                            ("Tray", FakeTray)):
            patcher = patch.object(self.app, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.app.set_language, "en")

    def tearDown(self):
        for application in self.windows:
            for window in {application.win, *application.get_windows()}:
                if window is not None:
                    if hasattr(window, "shutdown"):
                        window.shutdown()
                    window.destroy()
        self.pump(timeout=0.2)

    # ---- helpers ---------------------------------------------------------- #

    def pump(self, until=lambda: False, timeout=5.0) -> bool:
        context = GLib.MainContext.default()
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            for _ in range(500):  # a source that keeps re-arming must not block us
                if not context.pending():
                    break
                context.iteration(False)
            if until():
                return True
            time.sleep(0.01)
        return until()

    def open_window(self, tag="TEST", **settings):
        config = self.app.load_config()
        config.update(squadron_tag=tag, language="en", **settings)
        self.app.save_config(config)
        application = self.app.App()
        application.register(None)  # emits "startup": windows may be added after it
        application.win = self.app.MainWindow(application)
        self.windows.append(application)
        return application, application.win

    def loaded(self, **settings):
        application, win = self.open_window(**settings)
        self.assertTrue(self.pump(lambda: win.data is not None), "squadron never loaded")
        return application, win

    def labels(self, root):
        return [w.get_label() for w in walk(root) if isinstance(w, Gtk.Label)]

    # ---- tests ------------------------------------------------------------ #

    def test_startup_fetches_the_squadron_and_fills_the_tabs(self):
        _, win = self.loaded()
        self.assertEqual(self.fetched, ["TEST"])
        self.assertEqual(win.view_stack.get_visible_child_name(), "members")
        self.assertEqual(len(list(_direct_children(win.members_list))), 1 + len(TODAY))
        self.assertEqual(len(list(_direct_children(win.sre_ranking_list))), 3)
        self.assertTrue(self.app.HISTORY_DB.exists())  # today's snapshot was recorded

    def test_first_run_without_a_tag_opens_the_welcome_dialog(self):
        calls = []

        def welcome(window):
            calls.append(window)
            return GLib.SOURCE_REMOVE  # the idle source must not run again

        with patch.object(self.app.MainWindow, "show_welcome", welcome):
            self.open_window(tag="")
            self.pump(lambda: calls)
            self.pump(timeout=0.3)
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.fetched, [])

    def test_sre_tab_says_so_when_nobody_played(self):
        self.page = squadron(NOBODY)
        _, win = self.loaded()
        self.assertFalse(win.sre_ranking_list.get_visible())
        self.assertEqual(win.sre_ranking_note.get_text(),
                         "No member has taken part in the SRE yet.")

    def test_sre_ranking_shows_evolution_and_the_low_rating_marker(self):
        self.app.save_snapshot(squadron(YESTERDAY, days_ago=1))
        _, win = self.loaded(min_rating=500)
        ranking = win.sre_ranking_list
        self.assertIn("Participants: 3 of 5", win.sre_ranking_note.get_text())
        self.assertIn("Rating change since", win.sre_ranking_note.get_text())
        labels = self.labels(ranking)
        for expected in ("zed", "1,500", "+200", "±0", "+50"):
            self.assertIn(expected, labels)
        markers = [w for w in walk(ranking) if isinstance(w, Gtk.Image)
                   and w.get_icon_name() == "eye-open-negative-filled-symbolic"]
        self.assertEqual(len(markers), 1)  # only cara (300 <= 500)

    def test_background_settings_drive_the_tray_and_the_autostart_entry(self):
        application, win = self.loaded()
        dialog = self.app.SettingsDialog(win)
        self.assertFalse(dialog.autostart_row.get_sensitive())
        dialog.background_row.set_active(True)
        self.assertTrue(win.cfg["background"])
        self.assertTrue(dialog.autostart_row.get_sensitive())
        self.assertEqual([t.started for t in FakeTray.instances], [1])
        dialog.autostart_row.set_active(True)
        self.assertIn("--background", self.app.AUTOSTART_FILE.read_text())
        dialog.fetch_hours.set_value(12)
        self.assertEqual(self.app.load_config()["fetch_hours"], 12)
        dialog.background_row.set_active(False)
        self.assertFalse(dialog.autostart_row.get_active())
        self.assertFalse(self.app.AUTOSTART_FILE.exists())
        self.assertEqual(FakeTray.instances[0].stopped, 1)
        self.assertFalse(win._held)
        dialog.destroy()

    def test_closing_the_window_hides_it_only_in_background_mode(self):
        _, win = self.loaded()
        self.assertFalse(win._on_close_request())
        win.cfg["background"] = True
        self.assertTrue(win._on_close_request())
        self.assertFalse(win.get_visible())

    def test_periodic_fetch_only_when_due_and_without_changing_tab(self):
        _, win = self.loaded(background=True)
        win.view_stack.set_visible_child_name("history")
        win._on_tick()  # the data are fresh: nothing to do
        self.pump(timeout=0.3)
        self.assertEqual(self.fetched, ["TEST"])
        win.data = squadron(TODAY, hours_ago=10)
        win._on_tick()
        self.assertTrue(self.pump(lambda: len(self.fetched) == 2))
        self.pump(timeout=0.3)  # let the result reach the window
        self.assertEqual(win.view_stack.get_visible_child_name(), "history")

    def test_changing_the_language_rebuilds_the_window_in_place(self):
        application, win = self.loaded()
        win.view_stack.set_visible_child_name("sre")
        dialog = self.app.SettingsDialog(win)
        dialog.language_row.set_selected(dialog.language_codes.index("fr"))
        self.assertTrue(self.pump(lambda: application.win is not win), "window not rebuilt")
        new = application.win
        self.assertTrue(win._dead)
        self.assertEqual(new.view_stack.get_visible_child_name(), "sre")
        self.assertTrue(self.pump(lambda: new.data is not None))
        self.assertEqual(new.data["tag"], "TEST")
        self.assertTrue(new.sre_ranking_note.get_text().startswith("Participants : 3 sur 5"),
                        new.sre_ranking_note.get_text())
        self.assertEqual(self.fetched, ["TEST"])  # nothing was fetched again


if __name__ == "__main__":
    unittest.main()
