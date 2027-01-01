"""Smoke tests for GTK callbacks using the existing lightweight GTK stubs."""
import datetime as dt
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

try:
    import bs4
    import requests
    from tests.test_logic import load_app
except ImportError:
    load_app = None


@unittest.skipIf(load_app is None, "requests / beautifulsoup4 not installed")
class UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = load_app()

    def window(self):
        window = self.app.MainWindow.__new__(self.app.MainWindow)
        window.show_toast = MagicMock()
        window.data = None
        window._wtvector_generation = {}
        window._wtvector_generation_lock = threading.Lock()
        window._reload_history = MagicMock()
        return window

    def test_history_export_dialog_callback(self):
        window = self.window()
        dialog = MagicMock()
        file = MagicMock()
        file.get_path.return_value = "/tmp/history.json"
        dialog.save_finish.return_value = file
        with patch.object(self.app, "export_history",
                          return_value=Path("/tmp/history.json")) as export:
            window._on_history_export_dialog(dialog, MagicMock())
        export.assert_called_once_with(Path("/tmp/history.json"))
        window.show_toast.assert_called_once()

    def test_history_import_dialog_callback(self):
        window = self.window()
        dialog = MagicMock()
        file = MagicMock()
        file.get_path.return_value = "/tmp/history.json"
        dialog.open_finish.return_value = file
        with patch.object(self.app, "import_history", return_value=2) as import_history:
            window._on_history_import_dialog(dialog, MagicMock())
        import_history.assert_called_once_with(Path("/tmp/history.json"))
        window._reload_history.assert_called_once_with()
        window.show_toast.assert_called_once()

    def test_note_dialog_save_callback(self):
        dialog = self.app.NoteDialog.__new__(self.app.NoteDialog)
        dialog.app_window = MagicMock()
        dialog.member = {"name": "Alice"}
        dialog.tag = "T"
        dialog.status_row = MagicMock()
        dialog.note_row = MagicMock()
        dialog.status_row.get_text.return_value = "candidate"
        dialog.note_row.get_text.return_value = "Call Friday"
        dialog.force_close = MagicMock()
        dialog.app_window.search.get_text.return_value = ""
        with patch.object(self.app, "save_note") as save_note:
            dialog._on_save()
        save_note.assert_called_once_with("T", "Alice", "candidate", "Call Friday")
        dialog.app_window._reload_notes.assert_called_once_with()
        dialog.app_window.render_members.assert_called_once_with("")
        dialog.force_close.assert_called_once_with()

    def test_members_are_shown_before_wtvector_is_asked(self):
        window = self.window()
        window.cfg = {"wtvector_enabled": True}
        window.wtvector_client = MagicMock()
        data = {"tag": "T"}
        calls = []
        with patch.object(self.app, "cached_squadron", return_value=data), \
                patch.object(self.app.GLib, "idle_add",
                             side_effect=lambda f, *a: calls.append(f.__name__)), \
                patch.object(self.app, "enrich_with_wtvector",
                             side_effect=lambda *a: calls.append("wtvector") or data):
            window._fetch_worker("T")
        self.assertEqual((calls[0], calls[-1]), ("_set_busy", "_set_busy"))
        self.assertEqual(calls[1:-1], ["_on_data", "wtvector", "_on_wtvector"])
        self.assertEqual(window._wtvector_generation["t"], 1)

    def test_wtvector_result_is_added_to_the_shown_squadron(self):
        window = self.window()
        window.cfg = {"squadron_tag": "T"}
        window._data_by_tag = {"t": {"tag": "T", "members": []}}
        window.render_wtvector = MagicMock()
        window._on_wtvector({"tag": "T", "wtvector": {"clan": None}})
        self.assertEqual(window.data["wtvector"], {"clan": None})
        window.render_wtvector.assert_called_once_with()

    def test_stale_wtvector_result_is_ignored(self):
        window = self.window()
        window.cfg = {"squadron_tag": "T"}
        window._data_by_tag = {"t": {"tag": "T", "members": []}}
        window.render_wtvector = MagicMock()
        window._wtvector_generation["t"] = 2
        window._on_wtvector(
            {"tag": "T", "wtvector": {"clan": {"tag": "OLD"}}}, 1)
        self.assertNotIn("wtvector", window._data_by_tag["t"])
        window.render_wtvector.assert_not_called()
        window._on_wtvector(
            {"tag": "T", "wtvector": {"clan": {"tag": "NEW"}}}, 2)
        self.assertEqual(window.data["wtvector"]["clan"]["tag"], "NEW")

    def test_notes_are_moved_to_the_app_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp) / "notes.db", Path(tmp) / "wt-platoon" / "notes.db"
            self.app.save_note("T", "Alice", "candidate", "ok", path=old)
            self.app.migrate_notes(old, new)
            self.assertFalse(old.exists())
            self.assertEqual(self.app.load_notes("T", new)["Alice"]["note"], "ok")

    def test_foreign_notes_database_is_left_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp) / "notes.db", Path(tmp) / "wt-platoon" / "notes.db"
            old.write_bytes(b"")
            self.app.migrate_notes(old, new)
            self.assertTrue(old.exists())
            self.assertFalse(new.exists())

    def csv_window(self):
        self.app.set_language("en")
        window = self.window()
        window.data = {"tag": "TEST", "members": [
            {"name": "Alice", "rank": "Private", "personal_rating": 10,
             "activity": 0, "joined": "01.02.2025"}]}
        window.history = [
            (dt.date(2026, 12, 1), {"Alice": {"activity": 0}}),
            (dt.date(2026, 12, 2), {"Alice": {"activity": 0}}),
        ]
        window.cfg = {"inactive_days": 2}
        window.rank_filter = None
        window.search = MagicMock()
        window.search.get_text.return_value = ""
        return window

    def test_csv_export_creates_a_missing_downloads_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "Downloads"
            window = self.csv_window()
            with patch.object(self.app, "export_dir", return_value=missing):
                window.on_export_csv()
            exported = list(missing.glob("squadron_TEST_*.csv"))
            self.assertEqual(len(exported), 1)
            self.assertEqual(
                exported[0].read_text(encoding="utf-8").splitlines(),
                ["name,rank,personal_rating,activity,joined",
                 "Alice,Private,10,0,01.02.2025"])
            window.show_toast.assert_called_once()
            self.assertTrue(
                window.show_toast.call_args.args[0].startswith("CSV exported: "))

    def test_inactive_csv_export_creates_a_missing_downloads_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nested" / "Downloads"
            window = self.csv_window()
            with patch.object(self.app, "export_dir", return_value=missing):
                window.on_export_inactive()
            exported = list(missing.glob("squadron_TEST_inactive_*.csv"))
            self.assertEqual(len(exported), 1)
            lines = exported[0].read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertTrue(lines[1].startswith("Alice,Private,2025-02-01,2,"))
            window.show_toast.assert_called_once()
            self.assertTrue(
                window.show_toast.call_args.args[0].startswith("CSV exported: "))

    def test_csv_export_reports_an_uncreatable_directory_without_raising(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "Downloads"
            blocker.write_text("not a directory", encoding="utf-8")
            for callback in ("on_export_csv", "on_export_inactive"):
                with self.subTest(callback=callback):
                    window = self.csv_window()
                    with patch.object(self.app, "export_dir",
                                      return_value=blocker):
                        getattr(window, callback)()  # must not raise
                    window.show_toast.assert_called_once()
                    self.assertTrue(window.show_toast.call_args.args[0].startswith(
                        "Could not export CSV: "))

    def test_spinner_stays_until_every_fetch_is_done(self):
        window = self.window()
        window._busy, window.spinner = 0, MagicMock()
        window._set_busy(1)
        window._set_busy(1)
        window._set_busy(-1)
        window.spinner.set_visible.assert_called_with(True)
        window._set_busy(-1)
        window.spinner.set_visible.assert_called_with(False)

    def test_keyboard_callback(self):
        window = self.window()
        window.on_refresh = MagicMock()
        window.on_export_csv = MagicMock()
        gdk = types.SimpleNamespace(
            ModifierType=types.SimpleNamespace(CONTROL_MASK=1), KEY_r=114, KEY_e=101
        )
        with patch.object(self.app, "Gdk", gdk):
            self.assertTrue(window._on_key_pressed(None, 114, 0, 1))
            self.assertTrue(window._on_key_pressed(None, 101, 0, 1))
            self.assertFalse(window._on_key_pressed(None, 999, 0, 1))
        window.on_refresh.assert_called_once_with()
        window.on_export_csv.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
