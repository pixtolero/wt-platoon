"""Smoke tests for GTK callbacks using the existing lightweight GTK stubs."""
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
